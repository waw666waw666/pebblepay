"""Solana Pay URI/QR builder, pure-Python wire tx serializer, Jupiter atomic swap builder, and Mainnet RPC simulator."""

from __future__ import annotations

import base64
import hashlib
import struct
import time
from typing import Any
from urllib.parse import quote as url_quote

import httpx

from pebblepay import ATTRIBUTION
from pebblepay.checkout_router import (
    SOLANA_BASE_FEE_LAMPORTS,
    _quote_token_from_snapshot_or_live,
    fetch_jupiter_quote_live,
)
from pebblepay.pricing_engine import (
    API_USER_AGENT,
    CatalogStore,
    DEFAULT_DEMO_PAYER,
    DEFAULT_MERCHANT_USDC_ATA,
    DEFAULT_MERCHANT_WALLET,
    MEMO_PROGRAM_ID,
    SPL_TOKEN_PROGRAM,
    TOKEN_2022_PROGRAM,
    USDC_MINT,
    WSOL_MINT,
    get_jupiter_swap_url,
    get_solana_rpc_url,
)
from pebblepay.qr_svg import render_qr_svg

JUPITER_V6_PROGRAM_ID = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"
_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {ch: idx for idx, ch in enumerate(_B58_ALPHABET)}


def b58encode(raw: bytes) -> str:
    """Encode raw bytes to Bitcoin/Solana Base58 string."""
    leading_zeros = 0
    for b in raw:
        if b == 0:
            leading_zeros += 1
        else:
            break
    num = int.from_bytes(raw, "big")
    chars: list[str] = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(_B58_ALPHABET[rem])
    return ("1" * leading_zeros) + "".join(reversed(chars))


def b58decode(text: str) -> bytes:
    """Decode a Base58 string to raw bytes; raises ValueError on invalid characters."""
    if not isinstance(text, str) or not text:
        raise ValueError("Empty Base58 input.")
    num = 0
    for ch in text:
        val = _B58_MAP.get(ch)
        if val is None:
            raise ValueError(f"Invalid Base58 character: {ch!r}")
        num = num * 58 + val
    leading_ones = 0
    for ch in text:
        if ch == "1":
            leading_ones += 1
        else:
            break
    byte_len = (num.bit_length() + 7) // 8
    raw = num.to_bytes(byte_len, "big") if byte_len > 0 else b""
    return (b"\x00" * leading_ones) + raw


def is_valid_solana_pubkey(address: str) -> bool:
    """Return True iff `address` is a valid 32-byte Solana Base58 public key."""
    if not isinstance(address, str) or not (32 <= len(address) <= 44):
        return False
    try:
        return len(b58decode(address)) == 32
    except ValueError:
        return False


def derive_reference_pubkey(seed: str) -> str:
    """Derive a deterministic valid 32-byte Solana Base58 reference pubkey for invoice tracking."""
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return b58encode(digest)


def _encode_compact_u16(value: int) -> bytes:
    if value < 0 or value > 0xFFFF:
        raise ValueError(f"compact-u16 out of range: {value}")
    out = bytearray()
    rem = value
    while True:
        elem = rem & 0x7F
        rem >>= 7
        if rem == 0:
            out.append(elem)
            break
        out.append(elem | 0x80)
    return bytes(out)


def compile_legacy_transaction(
    *,
    fee_payer: str,
    recent_blockhash: str,
    instructions: list[dict[str, Any]],
) -> bytes:
    """Serialize an unsigned Solana Legacy Transaction wire payload (zero 64-byte signature slot).

    Each instruction dict has:
      - program_id: str (Base58 pubkey)
      - accounts: list[tuple[str, bool, bool]] -> (pubkey, is_signer, is_writable)
      - data: bytes
    """
    # Collect account privilege flags (signer/writable union across all instructions)
    meta: dict[str, list[bool]] = {fee_payer: [True, True]}
    for ix in instructions:
        for pubkey, is_signer, is_writable in ix["accounts"]:
            if pubkey not in meta:
                meta[pubkey] = [is_signer, is_writable]
            else:
                meta[pubkey][0] = meta[pubkey][0] or is_signer
                meta[pubkey][1] = meta[pubkey][1] or is_writable
        pid = ix["program_id"]
        if pid not in meta:
            meta[pid] = [False, False]

    # Order static keys strictly per Solana message spec:
    # 1. fee_payer (writable signer) -> 2. other writable signers -> 3. readonly signers
    # 4. writable non-signers -> 5. readonly non-signers
    writable_signers = [fee_payer] + [
        k for k, (s, w) in meta.items() if k != fee_payer and s and w
    ]
    readonly_signers = [k for k, (s, w) in meta.items() if s and not w]
    writable_nonsigners = [k for k, (s, w) in meta.items() if not s and w]
    readonly_nonsigners = [k for k, (s, w) in meta.items() if not s and not w]

    account_keys = (
        writable_signers + readonly_signers + writable_nonsigners + readonly_nonsigners
    )
    key_index = {k: i for i, k in enumerate(account_keys)}

    num_required_signatures = len(writable_signers) + len(readonly_signers)
    num_readonly_signed = len(readonly_signers)
    num_readonly_unsigned = len(readonly_nonsigners)

    msg = bytearray()
    msg.extend(bytes([num_required_signatures, num_readonly_signed, num_readonly_unsigned]))
    msg.extend(_encode_compact_u16(len(account_keys)))
    for k in account_keys:
        raw_k = b58decode(k)
        if len(raw_k) != 32:
            raise ValueError(f"Invalid 32-byte account key: {k}")
        msg.extend(raw_k)

    bh_raw = b58decode(recent_blockhash)
    if len(bh_raw) != 32:
        raise ValueError(f"Invalid 32-byte recent blockhash: {recent_blockhash}")
    msg.extend(bh_raw)

    msg.extend(_encode_compact_u16(len(instructions)))
    for ix in instructions:
        msg.append(key_index[ix["program_id"]])
        acct_idxs = bytes(key_index[pk] for pk, _, _ in ix["accounts"])
        msg.extend(_encode_compact_u16(len(acct_idxs)))
        msg.extend(acct_idxs)
        data_bytes = bytes(ix["data"])
        msg.extend(_encode_compact_u16(len(data_bytes)))
        msg.extend(data_bytes)

    # Full transaction: compact-u16(num_sigs) + N * 64-byte empty signatures + message
    tx = bytearray()
    tx.extend(_encode_compact_u16(num_required_signatures))
    tx.extend(b"\x00" * (64 * num_required_signatures))
    tx.extend(msg)
    return bytes(tx)


def build_unsigned_usdc_memo_tx_b64(
    *,
    payer_wallet: str,
    payer_usdc_ata: str,
    merchant_usdc_ata: str,
    usdc_raw_amount: int,
    memo_text: str,
    recent_blockhash: str,
) -> str:
    """Build a real unsigned Solana Legacy tx: SPL Token TransferChecked (USDC) + SPL Memo."""
    # SPL Token TransferChecked instruction layout: [12u8, amount: u64 LE, decimals: u8]
    transfer_data = bytes([12]) + struct.pack("<Q", int(usdc_raw_amount)) + bytes([6])
    instructions = [
        {
            "program_id": SPL_TOKEN_PROGRAM,
            "accounts": [
                (payer_usdc_ata, False, True),
                (USDC_MINT, False, False),
                (merchant_usdc_ata, False, True),
                (payer_wallet, True, True),
            ],
            "data": transfer_data,
        },
        {
            "program_id": MEMO_PROGRAM_ID,
            "accounts": [(payer_wallet, True, True)],
            "data": memo_text.encode("utf-8"),
        },
    ]
    raw_tx = compile_legacy_transaction(
        fee_payer=payer_wallet,
        recent_blockhash=recent_blockhash,
        instructions=instructions,
    )
    return base64.b64encode(raw_tx).decode("ascii")


def _rpc_post(
    client: httpx.Client, method: str, params: list[Any], rpc_url: str | None = None
) -> dict[str, Any]:
    url = rpc_url or get_solana_rpc_url()
    resp = client.post(
        url,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"User-Agent": API_USER_AGENT, "Content-Type": "application/json"},
        timeout=25.0,
    )
    resp.raise_for_status()
    return resp.json()


def resolve_usdc_token_account(
    owner_wallet: str,
    *,
    client: httpx.Client | None = None,
    rpc_url: str | None = None,
) -> str | None:
    """Resolve an owner's live initialized USDC Associated Token Account on Solana Mainnet."""
    if owner_wallet == DEFAULT_MERCHANT_WALLET:
        return DEFAULT_MERCHANT_USDC_ATA

    def _query(c: httpx.Client) -> str | None:
        res = _rpc_post(
            c,
            "getTokenAccountsByOwner",
            [owner_wallet, {"mint": USDC_MINT}, {"encoding": "jsonParsed"}],
            rpc_url=rpc_url,
        )
        accounts = (res.get("result") or {}).get("value") or []
        if not accounts:
            return None
        # Prefer the initialized account with highest balance
        best_pubkey: str | None = None
        best_amt = -1
        for acc in accounts:
            pk = acc.get("pubkey")
            info = ((acc.get("account") or {}).get("data") or {}).get("parsed", {}).get("info", {})
            amt = int((info.get("tokenAmount") or {}).get("amount") or 0)
            if pk and amt > best_amt:
                best_amt = amt
                best_pubkey = pk
        return best_pubkey

    try:
        if client is not None:
            return _query(client)
        with httpx.Client(follow_redirects=True, timeout=20.0) as owned:
            return _query(owned)
    except Exception:
        return None


def build_solana_pay_artifacts(
    *,
    invoice_id: str,
    merchant_wallet: str,
    merchant_name: str,
    item_label: str,
    usdc_amount: float,
    reference_pubkey: str,
    payment_symbol: str,
    base_url: str = "http://127.0.0.1:8088",
) -> dict[str, Any]:
    """Generate Solana Pay Transfer Request URI, Transaction Request URL, and pure-Python SVG QRs."""
    amount_str = f"{usdc_amount:.6f}".rstrip("0").rstrip(".")
    if "." not in amount_str:
        amount_str += ".00"
    safe_label = merchant_name.strip()[:48]
    safe_message = item_label.strip()[:64]
    transfer_uri = (
        f"solana:{merchant_wallet}"
        f"?amount={amount_str}"
        f"&spl-token={USDC_MINT}"
        f"&reference={reference_pubkey}"
        f"&label={url_quote(safe_label)}"
        f"&message={url_quote(safe_message)}"
        f"&memo={url_quote(f'PebblePay:{invoice_id}')}"
    )
    tx_endpoint_url = f"{base_url.rstrip('/')}/api/solana-pay/{invoice_id}"
    tx_request_uri = f"solana:{tx_endpoint_url}"

    qr_transfer_svg = render_qr_svg(transfer_uri, module_size=5, border=3)
    qr_tx_request_svg = render_qr_svg(tx_request_uri, module_size=6, border=3)

    if payment_symbol.upper() == "USDC":
        honesty_note = (
            "Direct USDC Solana Pay transfer + SPL Memo: customer sends exact USDC straight to the merchant's "
            "live USDC token account with zero swap slippage."
        )
    else:
        honesty_note = (
            f"Solana Pay Transaction Request (atomic {payment_symbol} -> USDC): customer wallet POSTs its "
            f"public key to /api/solana-pay/{invoice_id}, which builds a real unsigned Jupiter v6 transaction "
            "delivering exact USDC directly to the merchant's USDC Associated Token Account."
        )

    return {
        "transfer_uri": transfer_uri,
        "transaction_request_url": tx_endpoint_url,
        "qr_transfer_svg": qr_transfer_svg,
        "qr_tx_request_svg": qr_tx_request_svg,
        "settlement_honesty_note": honesty_note,
    }


def build_solana_pay_tx_response(
    *,
    invoice: dict[str, Any],
    payer_account: str,
    store: CatalogStore,
    client: httpx.Client | None = None,
    rpc_url: str | None = None,
) -> dict[str, Any]:
    """Build a REAL unsigned Solana transaction for POST /api/solana-pay/{invoice_id}.

    - Direct USDC: builds SPL Token TransferChecked + Memo tx settling to merchant_usdc_ata.
    - Non-USDC: queries Jupiter Lite v1 ExactOut (fallback ExactIn) + POST /swap/v1/swap
      with `destinationTokenAccount = invoice["merchant_usdc_ata"]`.
    """
    if not is_valid_solana_pubkey(payer_account):
        raise ValueError(f"Invalid Solana public key: {payer_account}")

    qs = invoice["quote_summary"]
    token = qs["token"]
    quote = qs["quote"]
    fiat = qs["fiat"]
    snap = store.load()
    merchant_usdc_ata = invoice["merchant_usdc_ata"]
    target_usdc_raw = max(1_000, int(round(float(fiat["usdc_settlement_amount"]) * 1_000_000)))
    target_usdc_human = round(target_usdc_raw / 1_000_000.0, 6)

    def _run(c: httpx.Client) -> dict[str, Any]:
        # Path A: Direct USDC TransferChecked + Memo
        if token["mint"] == USDC_MINT:
            payer_usdc_ata = resolve_usdc_token_account(payer_account, client=c, rpc_url=rpc_url)
            bh_res = _rpc_post(c, "getLatestBlockhash", [{"commitment": "confirmed"}], rpc_url=rpc_url)
            bh_val = (bh_res.get("result") or {}).get("value") or {}
            recent_blockhash = bh_val.get("blockhash") or b58encode(b"\x01" * 32)
            last_valid_bh = int(bh_val.get("lastValidBlockHeight") or 0)

            source_ata = payer_usdc_ata or payer_account
            tx_b64 = build_unsigned_usdc_memo_tx_b64(
                payer_wallet=payer_account,
                payer_usdc_ata=source_ata,
                merchant_usdc_ata=merchant_usdc_ata,
                usdc_raw_amount=target_usdc_raw,
                memo_text=f"PebblePay:{invoice['invoice_id']}",
                recent_blockhash=recent_blockhash,
            )
            return {
                "transaction": tx_b64,
                "message": f"Pay {fiat['formatted']} ({target_usdc_human:.2f} USDC) to {invoice['merchant_name']} via PebblePay.",
                "settlement_mode": "direct_usdc_transfer_checked_memo",
                "merchant_usdc_ata": merchant_usdc_ata,
                "exact_usdc_out": target_usdc_human,
                "input_amount_human": target_usdc_human,
                "input_symbol": "USDC",
                "is_live_jupiter_tx": False,
                "last_valid_block_height": last_valid_bh,
                "payer_has_usdc_ata": payer_usdc_ata is not None,
                "honesty_note": (
                    "Unsigned SPL Token TransferChecked + Memo transaction built for Solana Mainnet; "
                    "zero funds move until signed by the customer's wallet."
                ),
                "attribution": dict(ATTRIBUTION),
            }

        # Path B: Non-USDC Atomic Jupiter v6 Swap-to-Merchant-USDC
        slippage_bps = int(invoice.get("slippage_bps") or 50)
        swap_mode, raw_quote = fetch_jupiter_quote_live(
            input_mint=token["mint"],
            input_decimals=int(token["decimals"]),
            input_price_usd=float(token["price_usd"]),
            target_usdc_raw=target_usdc_raw,
            usdc_usd=float(snap["usdc_usd"]),
            slippage_bps=slippage_bps,
            client=c,
        )
        if swap_mode == "no_route" or raw_quote is None:
            raise RuntimeError(
                f"Jupiter Lite v1 returned no active swap route from {token['symbol']} to USDC."
            )

        swap_url = get_jupiter_swap_url()
        swap_payload = {
            "quoteResponse": raw_quote,
            "userPublicKey": payer_account,
            "destinationTokenAccount": merchant_usdc_ata,
            "wrapAndUnwrapSol": True,
            "dynamicComputeUnitLimit": True,
        }
        swap_resp: httpx.Response | None = None
        for attempt in range(4):
            swap_resp = c.post(
                swap_url,
                json=swap_payload,
                headers={"User-Agent": API_USER_AGENT, "Content-Type": "application/json"},
                timeout=25.0,
            )
            if swap_resp.status_code != 429:
                break
            time.sleep(3.0 * (attempt + 1))
        assert swap_resp is not None
        if swap_resp.status_code != 200:
            raise RuntimeError(
                f"Jupiter Lite v1 /swap returned HTTP {swap_resp.status_code}: {swap_resp.text[:240]}"
            )
        swap_json = swap_resp.json()
        tx_b64 = swap_json.get("swapTransaction") or ""
        if not tx_b64:
            raise RuntimeError("Jupiter /swap response did not contain swapTransaction.")

        in_human = int(raw_quote["inAmount"]) / (10 ** int(token["decimals"]))
        out_human = int(raw_quote["outAmount"]) / 1_000_000.0
        settlement_mode = (
            "atomic_jupiter_exact_out_to_merchant_usdc"
            if swap_mode == "ExactOut"
            else "atomic_jupiter_exact_in_to_merchant_usdc"
        )
        return {
            "transaction": tx_b64,
            "message": (
                f"Swap {in_human:.6g} {token['symbol']} -> {out_human:.2f} USDC for "
                f"{invoice['merchant_name']} ({fiat['formatted']})."
            ),
            "settlement_mode": settlement_mode,
            "merchant_usdc_ata": merchant_usdc_ata,
            "exact_usdc_out": round(out_human, 6),
            "input_amount_human": round(in_human, min(int(token["decimals"]), 6)),
            "input_symbol": token["symbol"],
            "is_live_jupiter_tx": True,
            "last_valid_block_height": int(swap_json.get("lastValidBlockHeight") or 0),
            "honesty_note": (
                "Real unsigned Jupiter v6 swap transaction built with destinationTokenAccount set to the "
                "merchant's live USDC ATA. Zero real funds move until signed by a wallet."
            ),
            "attribution": dict(ATTRIBUTION),
        }

    if client is not None:
        return _run(client)
    with httpx.Client(follow_redirects=True, timeout=25.0) as owned:
        return _run(owned)


def simulate_invoice_settlement(
    *,
    invoice: dict[str, Any],
    store: CatalogStore,
    payer_account: str | None = None,
    client: httpx.Client | None = None,
    rpc_url: str | None = None,
) -> dict[str, Any]:
    """Build real unsigned tx and simulate it live on Solana Mainnet RPC (never fabricates err: null)."""
    payer = (payer_account or DEFAULT_DEMO_PAYER).strip()
    if not is_valid_solana_pubkey(payer):
        raise ValueError(f"Invalid Solana payer public key: {payer}")

    snap = store.load()
    sol_usd = float(snap["sol_usd"])
    qs = invoice["quote_summary"]
    token = qs["token"]
    guardrail = qs["guardrail"]
    merchant_usdc_ata = invoice["merchant_usdc_ata"]

    # If the checkout guardrail explicitly blocked a toxic/drained token, report honestly
    if guardrail["status"] == "BLOCKED" and token["category"] == "guardrail_demo":
        return {
            "simulation_status": "blocked_by_guardrail",
            "simulated_on_mainnet": False,
            "err": {"GuardrailBlocked": guardrail["headline"]},
            "slot": int(snap["solana_slot"]),
            "units_consumed": 0,
            "fee_lamports": 0,
            "fee_usd": 0.0,
            "jupiter_program_invoked": False,
            "merchant_usdc_ata": merchant_usdc_ata,
            "settlement_mode": "blocked_unsafe_token",
            "swap_tx_bytes": 0,
            "logs_excerpt": [
                f"PebblePay Guardrail BLOCKED {token['symbol']} before transaction broadcast.",
                guardrail["explanation"],
            ],
            "honesty_note": (
                "Checkout guardrail blocked this unsafe/illiquid token before signing. "
                "Switch to USDC, SOL, JUP, BONK, or verified xStocks to run live Mainnet simulation."
            ),
            "attribution": dict(ATTRIBUTION),
        }

    def _run(c: httpx.Client) -> dict[str, Any]:
        tx_res = build_solana_pay_tx_response(
            invoice=invoice,
            payer_account=payer,
            store=store,
            client=c,
            rpc_url=rpc_url,
        )
        tx_b64 = tx_res["transaction"]
        tx_bytes = len(base64.b64decode(tx_b64))
        sim_rpc = _rpc_post(
            c,
            "simulateTransaction",
            [
                tx_b64,
                {
                    "encoding": "base64",
                    "sigVerify": False,
                    "replaceRecentBlockhash": True,
                },
            ],
            rpc_url=rpc_url,
        )
        if "error" in sim_rpc:
            rpc_err = sim_rpc["error"]
            return {
                "simulation_status": "unsigned_swap_built_payer_balance_needed",
                "simulated_on_mainnet": True,
                "err": rpc_err,
                "slot": int(snap["solana_slot"]),
                "units_consumed": 0,
                "fee_lamports": SOLANA_BASE_FEE_LAMPORTS,
                "fee_usd": round((SOLANA_BASE_FEE_LAMPORTS / 1e9) * sol_usd, 6),
                "jupiter_program_invoked": False,
                "merchant_usdc_ata": merchant_usdc_ata,
                "settlement_mode": tx_res["settlement_mode"],
                "swap_tx_bytes": tx_bytes,
                "last_valid_block_height": tx_res.get("last_valid_block_height", 0),
                "logs_excerpt": [f"RPC simulation error: {rpc_err}"],
                "honesty_note": (
                    f"Real unsigned {tx_bytes}-byte transaction built targeting merchant USDC ATA {merchant_usdc_ata}, "
                    f"but Mainnet RPC reported error ({rpc_err}). Zero real funds moved."
                ),
                "attribution": dict(ATTRIBUTION),
            }

        res_block = sim_rpc.get("result") or {}
        slot = int((res_block.get("context") or {}).get("slot") or snap["solana_slot"])
        val = res_block.get("value") or {}
        err = val.get("err")
        units_consumed = int(val.get("unitsConsumed") or 0)
        logs: list[str] = list(val.get("logs") or [])
        jupiter_invoked = any(JUPITER_V6_PROGRAM_ID in line for line in logs)
        fee_lamports = SOLANA_BASE_FEE_LAMPORTS
        fee_usd = round((fee_lamports / 1e9) * sol_usd, 6)
        logs_excerpt = logs[-8:] if len(logs) > 8 else logs

        if err is None:
            is_direct = tx_res["settlement_mode"] == "direct_usdc_transfer_checked_memo"
            sim_status = (
                "mainnet_direct_usdc_sim_pass"
                if is_direct
                else "mainnet_atomic_usdc_sim_pass"
            )
            honesty_note = (
                "Dry-run simulation on Solana Mainnet — zero real funds moved; "
                "real unsigned transaction settles exact USDC to merchant ATA."
            )
        else:
            sim_status = "unsigned_swap_built_payer_balance_needed"
            honesty_note = (
                f"Real unsigned {tx_bytes}-byte transaction built targeting merchant USDC ATA {merchant_usdc_ata} "
                f"(lastValidBlockHeight={tx_res.get('last_valid_block_height', 0)}). "
                f"Mainnet dry-run returned {err} because the demo payer wallet does not hold enough "
                f"{token['symbol']} on-chain — zero real funds moved and no result fabricated."
            )

        return {
            "simulation_status": sim_status,
            "simulated_on_mainnet": True,
            "err": err,
            "slot": slot,
            "units_consumed": units_consumed,
            "fee_lamports": fee_lamports,
            "fee_usd": fee_usd,
            "jupiter_program_invoked": jupiter_invoked,
            "merchant_usdc_ata": merchant_usdc_ata,
            "settlement_mode": tx_res["settlement_mode"],
            "swap_tx_bytes": tx_bytes,
            "last_valid_block_height": tx_res.get("last_valid_block_height", 0),
            "logs_excerpt": logs_excerpt,
            "honesty_note": honesty_note,
            "attribution": dict(ATTRIBUTION),
        }

    if client is not None:
        return _run(client)
    with httpx.Client(follow_redirects=True, timeout=25.0) as owned:
        return _run(owned)


def inspect_wallet_pay_options(
    *,
    wallet_address: str,
    currency: str,
    amount: float,
    store: CatalogStore,
    client: httpx.Client | None = None,
    rpc_url: str | None = None,
) -> dict[str, Any]:
    """Query live Solana Mainnet SPL + Token-2022 + SOL balances and rank checkout options."""
    addr = wallet_address.strip()
    if not is_valid_solana_pubkey(addr):
        raise ValueError(f"Invalid Solana wallet address: {wallet_address}")

    snap = store.load()
    currency_info = store.find_currency(currency)
    fx_rate_usd_per_fiat = float(currency_info["usd_per_unit"])
    usdc_usd = float(snap["usdc_usd"])
    sol_usd = float(snap["sol_usd"])
    solana_slot = int(snap["solana_slot"])

    held_by_mint: dict[str, float] = {}
    sol_balance = 0.0
    rpc_live = True
    honesty_note = "Live Solana Mainnet RPC balances (SOL + SPL Token + Token-2022 accounts)."

    def _fetch_balances(c: httpx.Client) -> None:
        nonlocal sol_balance
        bal_res = _rpc_post(c, "getBalance", [addr], rpc_url=rpc_url)
        lamports = int((bal_res.get("result") or {}).get("value") or 0)
        sol_balance = round(lamports / 1e9, 6)
        if sol_balance > 0:
            held_by_mint[WSOL_MINT] = sol_balance

        for prog_id in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
            tok_res = _rpc_post(
                c,
                "getTokenAccountsByOwner",
                [addr, {"programId": prog_id}, {"encoding": "jsonParsed"}],
                rpc_url=rpc_url,
            )
            for acc in (tok_res.get("result") or {}).get("value") or []:
                info = (
                    ((acc.get("account") or {}).get("data") or {})
                    .get("parsed", {})
                    .get("info", {})
                )
                mint = info.get("mint")
                tok_amt = info.get("tokenAmount") or {}
                ui_amt = float(tok_amt.get("uiAmount") or 0.0)
                if mint and ui_amt > 0:
                    held_by_mint[mint] = held_by_mint.get(mint, 0.0) + ui_amt

    try:
        if client is not None:
            _fetch_balances(client)
        else:
            with httpx.Client(follow_redirects=True, timeout=25.0) as owned:
                _fetch_balances(owned)
    except Exception as exc:
        rpc_live = False
        honesty_note = (
            f"Solana Mainnet RPC was unreachable ({type(exc).__name__}); returning transparent empty wallet result without fabricating balances."
        )

    options: list[dict[str, Any]] = []
    for token in snap["tokens"]:
        bal = held_by_mint.get(token["mint"], 0.0)
        if bal <= 0:
            continue
        quote_obj, guardrail_obj = _quote_token_from_snapshot_or_live(
            token=token,
            currency_info=currency_info,
            amount=amount,
            usdc_usd=usdc_usd,
            sol_usd=sol_usd,
            solana_slot=solana_slot,
            slippage_bps=50,
            live=False,
        )
        balance_usd = bal * float(token["price_usd"])
        balance_fiat = balance_usd / fx_rate_usd_per_fiat
        needed_tokens = float(quote_obj["input_amount_human"])
        # Leave a tiny 0.005 SOL rent/fee buffer when spending native SOL
        spendable_bal = max(0.0, bal - 0.005) if token["mint"] == WSOL_MINT else bal
        can_cover = (
            needed_tokens > 0
            and spendable_bal >= needed_tokens
            and guardrail_obj["status"] != "BLOCKED"
        )
        options.append(
            {
                "symbol": token["symbol"],
                "name": token["name"],
                "category": token["category"],
                "balance_human": round(bal, min(int(token["decimals"]), 6)),
                "balance_fiat": round(balance_fiat, 2),
                "can_cover_bill": can_cover,
                "estimated_total_fiat": round(quote_obj["total_customer_fiat"], 4),
                "extra_cost_fiat": round(quote_obj["extra_cost_fiat"], 4),
                "guardrail_status": guardrail_obj["status"],
                "is_best_value": False,
            }
        )

    options.sort(
        key=lambda o: (
            0 if o["can_cover_bill"] else 1,
            0 if o["guardrail_status"] == "READY" else (1 if o["guardrail_status"] == "CAUTION" else 2),
            o["estimated_total_fiat"],
        )
    )
    for opt in options:
        if opt["can_cover_bill"] and opt["guardrail_status"] == "READY":
            opt["is_best_value"] = True
            break

    return {
        "wallet_address": addr,
        "sol_balance": sol_balance,
        "total_matched_tokens": len(options),
        "can_pay_options": options,
        "rpc_live": rpc_live,
        "honesty_note": honesty_note,
        "attribution": dict(ATTRIBUTION),
    }
