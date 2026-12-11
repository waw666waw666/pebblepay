"""Live CoinGecko multi-fiat FX, batched GeckoTerminal liquidity, and Solana Mainnet mint verifier."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from pebblepay import ATTRIBUTION

API_USER_AGENT = "PebblePay/1.0"
DEFAULT_SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"
DEFAULT_JUPITER_QUOTE_URL = "https://lite-api.jup.ag/swap/v1/quote"
DEFAULT_JUPITER_SWAP_URL = "https://lite-api.jup.ag/swap/v1/swap"
GECKOTERMINAL_BASE_URL = "https://api.geckoterminal.com/api/v2"

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
WSOL_MINT = "So11111111111111111111111111111111111111112"
SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
MEMO_PROGRAM_ID = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"

DEFAULT_MERCHANT_WALLET = "86xCnPeV69n6t3DnyGvkKobf9FdN2H9oiVDdaMpo2MMY"
DEFAULT_MERCHANT_USDC_ATA = "9SHQTA66Ekh7ZgMnKWsjxXk6DwXku8przs45E8bcEe38"
DEFAULT_DEMO_PAYER = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
EVIDENCE_DIR = REPO_ROOT / "docs" / "evidence"
SNAPSHOT_PATH = DATA_DIR / "live_consumer_snapshot.json"
BENCHMARK_JSON_PATH = EVIDENCE_DIR / "pebblepay-benchmark.json"


@dataclass(frozen=True)
class ApiTierInfo:
    """Safe API tier metadata — never stores raw API keys or credentials."""

    tier: str  # "pro" | "demo" | "public_zero_key"
    base_url: str
    has_key: bool
    label: str


def detect_coingecko_tier() -> ApiTierInfo:
    """Detect active CoinGecko API tier without exposing or storing raw secrets."""
    if os.getenv("COINGECKO_PRO_API_KEY", "").strip():
        return ApiTierInfo(
            tier="pro",
            base_url="https://pro-api.coingecko.com/api/v3",
            has_key=True,
            label="CoinGecko Pro API",
        )
    if os.getenv("COINGECKO_DEMO_API_KEY", "").strip():
        return ApiTierInfo(
            tier="demo",
            base_url="https://api.coingecko.com/api/v3",
            has_key=True,
            label="CoinGecko Demo API",
        )
    return ApiTierInfo(
        tier="public_zero_key",
        base_url="https://api.coingecko.com/api/v3",
        has_key=False,
        label="CoinGecko Public Zero-Key API",
    )


def _coingecko_request_headers(tier: ApiTierInfo) -> dict[str, str]:
    headers = {"User-Agent": API_USER_AGENT, "Accept": "application/json"}
    if tier.tier == "pro":
        key = os.getenv("COINGECKO_PRO_API_KEY", "").strip()
        if key:
            headers["x-cg-pro-api-key"] = key
    elif tier.tier == "demo":
        key = os.getenv("COINGECKO_DEMO_API_KEY", "").strip()
        if key:
            headers["x-cg-demo-api-key"] = key
    return headers


def get_solana_rpc_url() -> str:
    return os.getenv("SOLANA_RPC_URL", DEFAULT_SOLANA_RPC_URL).strip() or DEFAULT_SOLANA_RPC_URL


def get_jupiter_quote_url() -> str:
    return os.getenv("JUPITER_QUOTE_URL", DEFAULT_JUPITER_QUOTE_URL).strip() or DEFAULT_JUPITER_QUOTE_URL


def get_jupiter_swap_url() -> str:
    quote_url = get_jupiter_quote_url()
    if quote_url.endswith("/quote"):
        return quote_url[: -len("/quote")] + "/swap"
    return DEFAULT_JUPITER_SWAP_URL


CURRENCY_SPECS: tuple[dict[str, Any], ...] = (
    {"code": "USD", "symbol": "$", "name": "US Dollar", "sample_amount": 9.50, "zero_decimal": False},
    {"code": "EUR", "symbol": "€", "name": "Euro", "sample_amount": 12.50, "zero_decimal": False},
    {"code": "GBP", "symbol": "£", "name": "British Pound", "sample_amount": 18.00, "zero_decimal": False},
    {"code": "CAD", "symbol": "C$", "name": "Canadian Dollar", "sample_amount": 16.00, "zero_decimal": False},
    {"code": "AUD", "symbol": "A$", "name": "Australian Dollar", "sample_amount": 19.00, "zero_decimal": False},
    {"code": "JPY", "symbol": "¥", "name": "Japanese Yen", "sample_amount": 1800.0, "zero_decimal": True},
    {"code": "MYR", "symbol": "RM", "name": "Malaysian Ringgit", "sample_amount": 45.00, "zero_decimal": False},
    {"code": "NGN", "symbol": "₦", "name": "Nigerian Naira", "sample_amount": 25000.0, "zero_decimal": True},
    {"code": "PHP", "symbol": "₱", "name": "Philippine Peso", "sample_amount": 850.00, "zero_decimal": False},
)

SUPPORTED_CURRENCY_CODES: tuple[str, ...] = tuple(c["code"] for c in CURRENCY_SPECS)
CURRENCY_SPEC_MAP: dict[str, dict[str, Any]] = {c["code"]: c for c in CURRENCY_SPECS}

MERCHANT_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "id": "paris_cafe",
        "merchant_name": "Café Lumi",
        "item_label": "2x Flat White + Almond Croissant",
        "currency": "EUR",
        "amount": 12.50,
        "merchant_wallet": DEFAULT_MERCHANT_WALLET,
        "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
    },
    {
        "id": "london_books",
        "merchant_name": "Daunt Books London",
        "item_label": "Hardcover Travel Essay + Canvas Tote",
        "currency": "GBP",
        "amount": 18.00,
        "merchant_wallet": DEFAULT_MERCHANT_WALLET,
        "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
    },
    {
        "id": "tokyo_ramen",
        "merchant_name": "Ichiran Ramen Shibuya",
        "item_label": "Tonkotsu Ramen + Matcha Pudding",
        "currency": "JPY",
        "amount": 1800.0,
        "merchant_wallet": DEFAULT_MERCHANT_WALLET,
        "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
    },
    {
        "id": "lagos_studio",
        "merchant_name": "Kola Design Studio Lagos",
        "item_label": "Brand Identity Vector Pack",
        "currency": "NGN",
        "amount": 25000.0,
        "merchant_wallet": DEFAULT_MERCHANT_WALLET,
        "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
    },
    {
        "id": "manila_market",
        "merchant_name": "Makati Fresh Market",
        "item_label": "Artisan Produce & Roast Basket",
        "currency": "PHP",
        "amount": 850.0,
        "merchant_wallet": DEFAULT_MERCHANT_WALLET,
        "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
    },
    {
        "id": "nyc_coffee",
        "merchant_name": "Driftwood Roasters NYC",
        "item_label": "Single-Origin Pour Over + Butter Scone",
        "currency": "USD",
        "amount": 9.50,
        "merchant_wallet": DEFAULT_MERCHANT_WALLET,
        "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
    },
)

DEMO_WALLETS: tuple[dict[str, str], ...] = (
    {
        "label": "Multi-Token Consumer Demo Wallet",
        "address": DEFAULT_DEMO_PAYER,
        "note": "Funded public Solana Mainnet wallet holding SOL, USDC, JUP, BONK, WIF, RAY, PYTH, JTO, and RENDER.",
    },
    {
        "label": "Active Retail & Token-2022 Wallet",
        "address": DEFAULT_MERCHANT_WALLET,
        "note": "Public Solana Mainnet merchant & consumer wallet with SOL, live USDC ATA, SPL, and Token-2022 holdings.",
    },
)

# 17 real Solana Mainnet tokens verified via getMultipleAccounts + GeckoTerminal + Jupiter Lite v1:
# 10 Everyday Consumer SPL tokens + 5 Verified Token-2022 xStock RWAs + 2 Real Guardrail Stress Tokens
CURATED_TOKEN_SPECS: tuple[dict[str, Any], ...] = (
    # --- Everyday Consumer Solana Tokens (10) ---
    {
        "symbol": "USDC",
        "name": "USD Coin",
        "mint": USDC_MINT,
        "decimals": 6,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "usd-coin",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "SOL",
        "name": "Solana",
        "mint": WSOL_MINT,
        "decimals": 9,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "solana",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "JUP",
        "name": "Jupiter",
        "mint": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        "decimals": 6,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "jupiter-exchange-solana",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "BONK",
        "name": "Bonk",
        "mint": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
        "decimals": 5,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "bonk",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "WIF",
        "name": "dogwifhat",
        "mint": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
        "decimals": 6,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "dogwifcoin",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "RAY",
        "name": "Raydium",
        "mint": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
        "decimals": 6,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "raydium",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "PYTH",
        "name": "Pyth Network",
        "mint": "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3",
        "decimals": 6,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "pyth-network",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "JTO",
        "name": "Jito",
        "mint": "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL",
        "decimals": 9,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "jito-governance-token",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "RENDER",
        "name": "Render",
        "mint": "rndrizKT3MK1iimdxRdWabcF7Zg7AR5T4nud4EkHBof",
        "decimals": 8,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "render-token",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "HNT",
        "name": "Helium",
        "mint": "hntyVP6YFm1Hg25TN9WGLqM12b8TQmcknKrdu1oxWux",
        "decimals": 8,
        "category": "everyday",
        "token_program": "spl",
        "coingecko_id": "helium",
        "default_verdict_hint": "READY",
    },
    # --- Verified Tokenized Real-World Assets (xStocks, Token-2022) (5) ---
    {
        "symbol": "GLDx",
        "name": "Gold xStock",
        "mint": "Xsv9hRk1z5ystj9MhnA7Lq4vjSsLwzL2nxrwmwtD3re",
        "decimals": 8,
        "category": "rwa",
        "token_program": "token2022",
        "coingecko_id": "gold-xstock",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "TSLAx",
        "name": "Tesla xStock",
        "mint": "XsDoVfqeBukxuZHWhdvWHBhgEHjGNst4MLodqsJHzoB",
        "decimals": 8,
        "category": "rwa",
        "token_program": "token2022",
        "coingecko_id": "tesla-xstock",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "NVDAx",
        "name": "NVIDIA xStock",
        "mint": "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh",
        "decimals": 8,
        "category": "rwa",
        "token_program": "token2022",
        "coingecko_id": "nvidia-xstock",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "SPCXx",
        "name": "SpaceX xStock",
        "mint": "Xs3oZwbHvqis4NYcf4YKWmEia2eC84wSiVrcYcTqpH8",
        "decimals": 8,
        "category": "rwa",
        "token_program": "token2022",
        "coingecko_id": "spacex-xstocks",
        "default_verdict_hint": "READY",
    },
    {
        "symbol": "BRK.Bx",
        "name": "Berkshire Hathaway xStock",
        "mint": "Xs6B6zawENwAbWVi7w92rjazLuAr5Az59qgWKcNb45x",
        "decimals": 8,
        "category": "rwa",
        "token_program": "token2022",
        "coingecko_id": "berkshire-hathaway-xstock",
        "default_verdict_hint": "READY",
    },
    # --- Live Guardrail Stress-Test Tokens (2) ---
    {
        "symbol": "Pixel",
        "name": "Tolys dog (Thin Pool Guardrail Demo)",
        "mint": "AmwfTUgQ7w4BDiJFPZqapCFZJJP6z87Ruuh6HHDjpump",
        "decimals": 6,
        "category": "guardrail_demo",
        "token_program": "token2022",
        "coingecko_id": None,
        "default_verdict_hint": "BLOCKED",
    },
    {
        "symbol": "ZOTH",
        "name": "Zoth (Drained Pool Trap Guardrail Demo)",
        "mint": "J1LWmqu9RAYFoHUoVWvnagK2nqfA9HDXxqP8XuThXGLT",
        "decimals": 6,
        "category": "guardrail_demo",
        "token_program": "spl",
        "coingecko_id": None,
        "default_verdict_hint": "BLOCKED",
    },
)


def format_fiat_amount(currency_code: str, amount: float) -> str:
    """Format a fiat amount cleanly with the local currency symbol."""
    spec = CURRENCY_SPEC_MAP[currency_code.upper()]
    sym = spec["symbol"]
    if spec["zero_decimal"]:
        return f"{sym}{amount:,.0f}" if abs(amount - round(amount)) < 0.005 else f"{sym}{amount:,.2f}"
    return f"{sym}{amount:,.2f}"


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _get_with_retry(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 25.0,
    max_attempts: int = 4,
) -> httpx.Response:
    last_resp: httpx.Response | None = None
    for attempt in range(max_attempts):
        resp = client.get(url, params=params, headers=headers, timeout=timeout)
        last_resp = resp
        if resp.status_code != 429:
            return resp
        retry_after = resp.headers.get("Retry-After")
        wait_s = float(retry_after) if retry_after and retry_after.isdigit() else (6.0 * (attempt + 1))
        time.sleep(min(wait_s, 30.0))
    assert last_resp is not None
    return last_resp


def fetch_coingecko_fx_and_prices(
    client: httpx.Client,
    token_specs: tuple[dict[str, Any], ...] = CURATED_TOKEN_SPECS,
) -> tuple[dict[str, Any], ApiTierInfo]:
    """Fetch 9-currency FX + token USD prices & 24h changes in ONE CoinGecko /simple/price call."""
    tier = detect_coingecko_tier()
    cg_ids = sorted({t["coingecko_id"] for t in token_specs if t.get("coingecko_id")})
    vs_currencies = ",".join(c.lower() for c in SUPPORTED_CURRENCY_CODES)
    resp = _get_with_retry(
        client,
        f"{tier.base_url}/simple/price",
        params={
            "ids": ",".join(cg_ids),
            "vs_currencies": vs_currencies,
            "include_24hr_change": "true",
        },
        headers=_coingecko_request_headers(tier),
        timeout=25.0,
    )
    resp.raise_for_status()
    return resp.json(), tier


def fetch_geckoterminal_tokens_multi(
    client: httpx.Client, mints: list[str]
) -> dict[str, dict[str, Any]]:
    """Fetch on-chain prices, total USD reserves, and 24h volume for up to 30 mints in ONE call."""
    if not mints:
        return {}
    url = f"{GECKOTERMINAL_BASE_URL}/networks/solana/tokens/multi/{','.join(mints)}"
    resp = _get_with_retry(
        client,
        url,
        headers={"User-Agent": API_USER_AGENT, "Accept": "application/json"},
        timeout=25.0,
    )
    resp.raise_for_status()
    result: dict[str, dict[str, Any]] = {}
    for entry in resp.json().get("data", []):
        attrs = entry.get("attributes") or {}
        addr = attrs.get("address")
        if addr:
            result[addr] = {
                "symbol": attrs.get("symbol"),
                "name": attrs.get("name"),
                "decimals": attrs.get("decimals"),
                "price_usd": _safe_float(attrs.get("price_usd"), 0.0),
                "reserve_usd": _safe_float(attrs.get("total_reserve_in_usd"), 0.0),
                "volume_24h_usd": _safe_float((attrs.get("volume_usd") or {}).get("h24"), 0.0),
                "coingecko_coin_id": attrs.get("coingecko_coin_id"),
            }
    return result


def verify_mints_on_mainnet_rpc(
    client: httpx.Client, mints: list[str], rpc_url: str | None = None
) -> tuple[int, dict[str, dict[str, Any]]]:
    """Verify mints live on Solana Mainnet via batched getMultipleAccounts (jsonParsed) + getSlot."""
    url = rpc_url or get_solana_rpc_url()
    headers = {"User-Agent": API_USER_AGENT, "Content-Type": "application/json"}

    slot_resp = client.post(
        url,
        json={"jsonrpc": "2.0", "id": 1, "method": "getSlot", "params": []},
        headers=headers,
        timeout=20.0,
    )
    slot_resp.raise_for_status()
    slot = int(slot_resp.json()["result"])

    acct_resp = client.post(
        url,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "getMultipleAccounts",
            "params": [mints, {"encoding": "jsonParsed"}],
        },
        headers=headers,
        timeout=25.0,
    )
    acct_resp.raise_for_status()
    values = acct_resp.json().get("result", {}).get("value", [])

    verified: dict[str, dict[str, Any]] = {}
    for mint, val in zip(mints, values):
        if not val:
            verified[mint] = {"on_chain_verified": False}
            continue
        owner = val.get("owner", "")
        parsed = (val.get("data") or {}).get("parsed") or {}
        info = parsed.get("info") or {}
        decimals = info.get("decimals")
        is_init = bool(info.get("isInitialized", False))
        if owner == TOKEN_2022_PROGRAM:
            prog = "token2022"
        elif owner == SPL_TOKEN_PROGRAM:
            prog = "spl"
        else:
            prog = "unknown"
        verified[mint] = {
            "on_chain_verified": is_init and decimals is not None and prog in ("spl", "token2022"),
            "decimals": int(decimals) if decimals is not None else None,
            "token_program": prog,
            "owner": owner,
        }
    return slot, verified


def capture_live_consumer_snapshot(
    *,
    save_path: Path | None = SNAPSHOT_PATH,
    rpc_url: str | None = None,
) -> dict[str, Any]:
    """Capture a 100% live snapshot from CoinGecko, GeckoTerminal, and Solana Mainnet RPC.

    Drops any RWA or token mint that fails live Mainnet RPC + GeckoTerminal verification.
    """
    mints = [t["mint"] for t in CURATED_TOKEN_SPECS]
    with httpx.Client(follow_redirects=True, timeout=30.0) as client:
        cg_data, tier = fetch_coingecko_fx_and_prices(client, CURATED_TOKEN_SPECS)
        gt_data = fetch_geckoterminal_tokens_multi(client, mints)
        solana_slot, rpc_verified = verify_mints_on_mainnet_rpc(client, mints, rpc_url=rpc_url)

    # Derive live 9-currency FX table from CoinGecko `usd-coin` (anchored to USD)
    usdc_cg = cg_data.get("usd-coin") or {}
    usdc_usd = _safe_float(usdc_cg.get("usd"), 1.0)
    if usdc_usd <= 0:
        usdc_usd = 1.0

    currencies: list[dict[str, Any]] = []
    for cspec in CURRENCY_SPECS:
        code = cspec["code"]
        low = code.lower()
        if code == "USD":
            units_per_usd = 1.0
            usd_per_unit = 1.0
        else:
            usdc_in_fiat = _safe_float(usdc_cg.get(low), 0.0)
            if usdc_in_fiat <= 0:
                raise RuntimeError(f"CoinGecko did not return live FX rate for currency {code}.")
            units_per_usd = usdc_in_fiat / usdc_usd
            usd_per_unit = 1.0 / units_per_usd
        currencies.append(
            {
                "code": code,
                "symbol": cspec["symbol"],
                "name": cspec["name"],
                "usd_per_unit": round(usd_per_unit, 8),
                "units_per_usd": round(units_per_usd, 6),
                "sample_amount": cspec["sample_amount"],
            }
        )

    tokens: list[dict[str, Any]] = []
    dropped_mints: list[dict[str, str]] = []
    for spec in CURATED_TOKEN_SPECS:
        mint = spec["mint"]
        rpc_info = rpc_verified.get(mint) or {}
        gt_info = gt_data.get(mint) or {}
        cg_id = spec.get("coingecko_id")
        cg_entry = cg_data.get(cg_id) if cg_id else None

        on_chain_ok = bool(rpc_info.get("on_chain_verified", False))
        gt_price = _safe_float(gt_info.get("price_usd"), 0.0)
        cg_price = _safe_float((cg_entry or {}).get("usd"), 0.0)
        price_usd = cg_price if cg_price > 0 else gt_price

        # Strictly require live on-chain verification + live market price (never ship unverified RWAs!)
        if not on_chain_ok or price_usd <= 0 or mint not in gt_data:
            dropped_mints.append(
                {
                    "symbol": spec["symbol"],
                    "mint": mint,
                    "reason": f"on_chain_ok={on_chain_ok}, price_usd={price_usd}, in_gt={mint in gt_data}",
                }
            )
            continue

        change_24h = _safe_float((cg_entry or {}).get("usd_24h_change"), 0.0)
        tokens.append(
            {
                "symbol": spec["symbol"],
                "name": spec["name"],
                "mint": mint,
                "decimals": int(rpc_info["decimals"]),
                "category": spec["category"],
                "token_program": rpc_info["token_program"],
                "coingecko_id": cg_id or gt_info.get("coingecko_coin_id"),
                "price_usd": price_usd,
                "change_24h_pct": round(change_24h, 4),
                "reserve_usd": round(_safe_float(gt_info.get("reserve_usd"), 0.0), 4),
                "volume_24h_usd": round(_safe_float(gt_info.get("volume_24h_usd"), 0.0), 2),
                "on_chain_verified": True,
                "default_verdict_hint": spec["default_verdict_hint"],
                "recorded_quote": None,  # Populated by benchmark run with live Jupiter quotes
            }
        )

    sol_entry = next((t for t in tokens if t["symbol"] == "SOL"), None)
    sol_usd = sol_entry["price_usd"] if sol_entry else _safe_float((cg_data.get("solana") or {}).get("usd"), 0.0)

    snapshot: dict[str, Any] = {
        "captured_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "solana_slot": solana_slot,
        "api_tier": tier.tier,
        "sol_usd": sol_usd,
        "usdc_usd": usdc_usd,
        "currencies": currencies,
        "presets": list(MERCHANT_PRESETS),
        "tokens": tokens,
        "dropped_mints": dropped_mints,
        "demo_wallets": list(DEMO_WALLETS),
        "attribution": dict(ATTRIBUTION),
    }

    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return snapshot


class CatalogStore:
    """Thread-safe snapshot-backed catalog store with optional TTL live refresh."""

    def __init__(self, snapshot_path: Path = SNAPSHOT_PATH, ttl_seconds: int = 180) -> None:
        self.snapshot_path = snapshot_path
        self.ttl_seconds = ttl_seconds
        self._snapshot: dict[str, Any] | None = None
        self._loaded_at: float = 0.0

    def load(self, *, force_reload_disk: bool = False) -> dict[str, Any]:
        if self._snapshot is not None and not force_reload_disk:
            return self._snapshot
        if self.snapshot_path.exists():
            raw = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
            self._snapshot = raw
            self._loaded_at = time.monotonic()
            return raw
        # No snapshot on disk yet: capture live once
        snap = capture_live_consumer_snapshot(save_path=self.snapshot_path)
        self._snapshot = snap
        self._loaded_at = time.monotonic()
        return snap

    def get_snapshot(self, *, allow_live_refresh: bool = False) -> dict[str, Any]:
        snap = self.load()
        if allow_live_refresh and (time.monotonic() - self._loaded_at) > self.ttl_seconds:
            try:
                snap = capture_live_consumer_snapshot(save_path=self.snapshot_path)
                self._snapshot = snap
                self._loaded_at = time.monotonic()
            except Exception:
                # Honest transparent fallback to recorded live Mainnet snapshot
                pass
        return snap

    def find_currency(self, currency_code: str) -> dict[str, Any]:
        snap = self.load()
        code = currency_code.strip().upper()
        for c in snap["currencies"]:
            if c["code"] == code:
                return c
        raise ValueError(
            f"Unsupported currency '{currency_code}'. Supported: {', '.join(SUPPORTED_CURRENCY_CODES)}."
        )

    def find_token(self, mint_or_symbol: str) -> dict[str, Any]:
        snap = self.load()
        q = mint_or_symbol.strip()
        q_low = q.lower()
        for t in snap["tokens"]:
            if t["mint"] == q or t["symbol"].lower() == q_low:
                return t
        raise LookupError(f"Token '{mint_or_symbol}' not found in verified PebblePay catalog.")

    def public_catalog_payload(self) -> dict[str, Any]:
        snap = self.load()
        tier = detect_coingecko_tier()
        clean_tokens = [
            {
                "symbol": t["symbol"],
                "name": t["name"],
                "mint": t["mint"],
                "decimals": t["decimals"],
                "category": t["category"],
                "token_program": t["token_program"],
                "coingecko_id": t.get("coingecko_id"),
                "price_usd": t["price_usd"],
                "change_24h_pct": t["change_24h_pct"],
                "reserve_usd": t["reserve_usd"],
                "volume_24h_usd": t["volume_24h_usd"],
                "on_chain_verified": t["on_chain_verified"],
                "default_verdict_hint": t["default_verdict_hint"],
            }
            for t in snap["tokens"]
        ]
        return {
            "captured_at_utc": snap["captured_at_utc"],
            "solana_slot": snap["solana_slot"],
            "api_tier": tier.tier,
            "sol_usd": snap["sol_usd"],
            "usdc_usd": snap["usdc_usd"],
            "currencies": snap["currencies"],
            "presets": snap["presets"],
            "tokens": clean_tokens,
            "demo_wallets": snap["demo_wallets"],
            "attribution": dict(ATTRIBUTION),
        }
