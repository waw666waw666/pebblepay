"""Consumer multi-fiat checkout pricing, Jupiter ExactOut/ExactIn router, and safety guardrails."""

from __future__ import annotations

import math
import time
from typing import Any

import httpx

from pebblepay import ATTRIBUTION
from pebblepay.pricing_engine import (
    API_USER_AGENT,
    CatalogStore,
    USDC_MINT,
    format_fiat_amount,
    get_jupiter_quote_url,
)

SOLANA_BASE_FEE_LAMPORTS = 5_000
CARD_FEE_PERCENT = 0.029
CARD_FEE_FIXED_USD = 0.30

# Consumer guardrail thresholds
MIN_RESERVE_BLOCK_USD = 25_000.0
MIN_RESERVE_CAUTION_USD = 100_000.0
MAX_ORDER_SHARE_CAUTION_PCT = 0.50
MAX_ORDER_SHARE_BLOCK_PCT = 2.00
MAX_COST_CAUTION_PCT = 0.75
MAX_COST_BLOCK_PCT = 3.00
MAX_IMPACT_CAUTION_PCT = 0.75
MAX_IMPACT_BLOCK_PCT = 3.00


def _round_token_amount(amount: float, decimals: int) -> float:
    if amount == 0:
        return 0.0
    if amount >= 1000:
        return round(amount, 2)
    if amount >= 1:
        return round(amount, min(decimals, 4))
    return round(amount, min(decimals, 6))


def _extract_route_labels(quote_json: dict[str, Any]) -> list[str]:
    labels: list[str] = []
    for step in quote_json.get("routePlan") or []:
        label = (step.get("swapInfo") or {}).get("label")
        if label and label not in labels:
            labels.append(str(label))
    return labels or ["Jupiter Aggregator"]


# Short TTL cache for live Jupiter quotes so /api/quote -> /api/invoices never double-hits Jupiter
_JUPITER_QUOTE_CACHE: dict[tuple[str, int, int], tuple[float, str, dict[str, Any] | None]] = {}
_JUPITER_QUOTE_CACHE_TTL_SEC = 20.0


def fetch_jupiter_quote_live(
    *,
    input_mint: str,
    input_decimals: int,
    input_price_usd: float,
    target_usdc_raw: int,
    usdc_usd: float,
    slippage_bps: int = 50,
    client: httpx.Client | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """Query Jupiter Lite v1 ExactOut -> exact merchant USDC raw amount, with calibrated ExactIn fallback.

    Returns (swap_mode, raw_jupiter_quote_response | None).
    swap_mode is one of: "ExactOut", "ExactIn_fallback", "no_route".
    """
    cache_key = (input_mint, int(target_usdc_raw), int(slippage_bps))
    now = time.monotonic()
    if client is None:
        cached = _JUPITER_QUOTE_CACHE.get(cache_key)
        if cached is not None and (now - cached[0]) < _JUPITER_QUOTE_CACHE_TTL_SEC:
            return cached[1], cached[2]

    quote_url = get_jupiter_quote_url()
    headers = {"User-Agent": API_USER_AGENT, "Accept": "application/json"}

    def _jup_get(c: httpx.Client, params: dict[str, str]) -> httpx.Response:
        last: httpx.Response | None = None
        for attempt in range(2):
            r = c.get(quote_url, params=params, headers=headers, timeout=10.0)
            last = r
            if r.status_code != 429:
                return r
            time.sleep(0.8 * (attempt + 1))
        assert last is not None
        return last

    def _run(c: httpx.Client) -> tuple[str, dict[str, Any] | None]:
        # 1. Primary path: Jupiter ExactOut locks the exact USDC amount delivered to merchant ATA
        eo_resp = _jup_get(
            c,
            {
                "inputMint": input_mint,
                "outputMint": USDC_MINT,
                "amount": str(target_usdc_raw),
                "swapMode": "ExactOut",
                "slippageBps": str(slippage_bps),
            },
        )
        if eo_resp.status_code == 200:
            payload = eo_resp.json()
            if payload.get("inAmount") and payload.get("outAmount"):
                return "ExactOut", payload

        # 2. Fallback path: Jupiter ExactIn (required for Token-2022 xStock pools & thin AMMs)
        if input_price_usd <= 0:
            return "no_route", None

        target_usd = (target_usdc_raw / 1_000_000.0) * max(usdc_usd, 0.95)
        est_in_tokens = target_usd / input_price_usd
        est_in_raw = max(1, int(round(est_in_tokens * (10**input_decimals))))

        ei_resp = _jup_get(
            c,
            {
                "inputMint": input_mint,
                "outputMint": USDC_MINT,
                "amount": str(est_in_raw),
                "swapMode": "ExactIn",
                "slippageBps": str(slippage_bps),
            },
        )
        if ei_resp.status_code != 200:
            return "no_route", None

        first_quote = ei_resp.json()
        out_raw = int(first_quote.get("outAmount") or 0)
        if out_raw <= 0:
            return "no_route", None

        # If pool is healthy (delivers >= 50% of target) but slightly under exact target, calibrate once
        if target_usdc_raw * 0.50 <= out_raw < target_usdc_raw:
            ratio = target_usdc_raw / out_raw
            adj_in_raw = max(est_in_raw + 1, math.ceil(est_in_raw * ratio * 1.0005))
            ei_resp2 = _jup_get(
                c,
                {
                    "inputMint": input_mint,
                    "outputMint": USDC_MINT,
                    "amount": str(adj_in_raw),
                    "swapMode": "ExactIn",
                    "slippageBps": str(slippage_bps),
                },
            )
            if ei_resp2.status_code == 200:
                second_quote = ei_resp2.json()
                if int(second_quote.get("outAmount") or 0) > 0:
                    return "ExactIn_fallback", second_quote

        return "ExactIn_fallback", first_quote

    if client is not None:
        return _run(client)
    with httpx.Client(follow_redirects=True, timeout=12.0) as owned_client:
        res_mode, res_payload = _run(owned_client)
        if len(_JUPITER_QUOTE_CACHE) >= 128:
            _JUPITER_QUOTE_CACHE.clear()
        _JUPITER_QUOTE_CACHE[cache_key] = (time.monotonic(), res_mode, res_payload)
        return res_mode, res_payload


def _evaluate_guardrail(
    *,
    token: dict[str, Any],
    usd_equivalent: float,
    usdc_settlement_amount: float,
    fx_rate_usd_per_fiat: float,
    swap_mode: str,
    output_usdc_human: float,
    price_impact_pct: float,
    extra_cost_pct: float,
    extra_cost_fiat: float,
    usdc_extra_cost_fiat: float,
) -> dict[str, Any]:
    """Produce a plain-language 3-tier consumer safety verdict (READY / CAUTION / BLOCKED)."""
    is_usdc = token["mint"] == USDC_MINT
    reserve_usd = float(token.get("reserve_usd") or 0.0)
    volume_24h = float(token.get("volume_24h_usd") or 0.0)
    on_chain_verified = bool(token.get("on_chain_verified", False))

    checks: list[dict[str, Any]] = []
    block_reasons: list[str] = []
    caution_reasons: list[str] = []

    # Check 1: On-chain mint verified
    checks.append(
        {
            "label": "On-Chain Mint Verified",
            "passed": on_chain_verified,
            "detail": (
                f"Verified on Solana Mainnet ({token['token_program'].upper()}, {token['decimals']} decimals)."
                if on_chain_verified
                else "Mint could not be verified on Solana Mainnet."
            ),
        }
    )
    if not on_chain_verified:
        block_reasons.append("mint is not verified on Solana Mainnet")

    # Check 2: Pool liquidity depth (GeckoTerminal)
    if is_usdc:
        checks.append(
            {
                "label": "Settlement Liquidity",
                "passed": True,
                "detail": f"Direct USDC settlement — zero swap required (${reserve_usd:,.0f} on-chain liquidity).",
            }
        )
    else:
        liq_ok = reserve_usd >= MIN_RESERVE_CAUTION_USD
        if reserve_usd < MIN_RESERVE_BLOCK_USD:
            block_reasons.append(f"on-chain liquidity is critically thin (${reserve_usd:,.2f} < ${MIN_RESERVE_BLOCK_USD:,.0f})")
            liq_detail = f"Critically thin GeckoTerminal pool reserve (${reserve_usd:,.2f}) — unsafe for checkout."
        elif reserve_usd < MIN_RESERVE_CAUTION_USD:
            caution_reasons.append(f"moderate pool liquidity (${reserve_usd:,.0f})")
            liq_detail = f"Moderate pool depth (${reserve_usd:,.0f}); larger bills may incur noticeable slippage."
        else:
            liq_detail = f"Deep GeckoTerminal pool liquidity (${reserve_usd:,.0f} reserve)."
        checks.append({"label": "Pool Liquidity Depth", "passed": liq_ok, "detail": liq_detail})

    # Check 3: Order size vs pool depth
    if not is_usdc:
        order_share_pct = (usd_equivalent / reserve_usd * 100.0) if reserve_usd > 0 else 100.0
        share_ok = order_share_pct <= MAX_ORDER_SHARE_CAUTION_PCT
        if order_share_pct > MAX_ORDER_SHARE_BLOCK_PCT:
            block_reasons.append(f"bill equals {order_share_pct:.1f}% of the token's on-chain pool")
            share_detail = f"Order is {order_share_pct:.2f}% of total pool depth (limit: {MAX_ORDER_SHARE_BLOCK_PCT:.1f}%)."
        elif order_share_pct > MAX_ORDER_SHARE_CAUTION_PCT:
            caution_reasons.append(f"bill is {order_share_pct:.2f}% of pool depth")
            share_detail = f"Order is {order_share_pct:.2f}% of pool depth — keep slippage tight."
        else:
            share_detail = f"Order is only {order_share_pct:.4f}% of pool liquidity."
        checks.append({"label": "Bill vs Pool Size", "passed": share_ok, "detail": share_detail})

    # Check 4: Wash-trade / drained-pool anomaly detector
    if not is_usdc:
        drained_trap = reserve_usd < 1_000.0 and volume_24h > 50_000.0
        checks.append(
            {
                "label": "Pool Integrity Check",
                "passed": not drained_trap,
                "detail": (
                    f"Drained/wash-traded pool trap detected: ${volume_24h:,.0f} reported 24h volume on only ${reserve_usd:,.4f} reserve."
                    if drained_trap
                    else "Volume-to-liquidity ratio looks consistent with genuine DEX depth."
                ),
            }
        )
        if drained_trap:
            block_reasons.append("drained pool with anomalous wash-trade volume detected")

    # Check 5: Live swap route & execution cost
    shortfall = (not is_usdc) and (
        swap_mode == "no_route" or output_usdc_human < usdc_settlement_amount * 0.95
    )
    if swap_mode == "no_route":
        block_reasons.append("no active Jupiter route to USDC")
        exec_ok = False
        exec_detail = "No active Jupiter swap route available to settle merchant USDC."
    elif shortfall:
        recovery_pct = (output_usdc_human / max(usdc_settlement_amount, 1e-9)) * 100.0
        block_reasons.append(f"swap only delivers {recovery_pct:.2f}% of the merchant's required USDC")
        exec_ok = False
        exec_detail = (
            f"Severe value loss: Jupiter returns only ${output_usdc_human:,.4f} USDC "
            f"({recovery_pct:.2f}% of the ${usdc_settlement_amount:,.2f} bill)."
        )
    elif price_impact_pct >= MAX_IMPACT_BLOCK_PCT or extra_cost_pct >= MAX_COST_BLOCK_PCT:
        block_reasons.append(f"checkout spread/impact is too high ({extra_cost_pct:.2f}% extra cost)")
        exec_ok = False
        exec_detail = f"Extra checkout cost ({extra_cost_pct:.2f}%) or price impact ({price_impact_pct:.2f}%) exceeds 3.0% cap."
    elif price_impact_pct >= MAX_IMPACT_CAUTION_PCT or extra_cost_pct >= MAX_COST_CAUTION_PCT:
        caution_reasons.append(f"elevated swap spread ({extra_cost_pct:.2f}%)")
        exec_ok = False
        exec_detail = f"Elevated swap cost ({extra_cost_pct:.2f}% / {price_impact_pct:.2f}% impact) — cheaper options available."
    else:
        exec_ok = True
        mode_desc = "Direct USDC" if is_usdc else f"Jupiter {swap_mode}"
        exec_detail = f"{mode_desc} delivers exact merchant USDC at {extra_cost_pct:.2f}% extra cost ({price_impact_pct:.3f}% impact)."
    checks.append({"label": "Swap Cost & Execution", "passed": exec_ok, "detail": exec_detail})

    savings_by_switching = max(0.0, round(extra_cost_fiat - usdc_extra_cost_fiat, 4))
    recommended_switch = "USDC" if not is_usdc else "USDC"

    if block_reasons:
        return {
            "status": "BLOCKED",
            "badge_label": "Blocked — Unsafe to Spend",
            "headline": f"PebblePay blocked paying with {token['symbol']} to protect your money.",
            "explanation": (
                f"Blocked because {'; '.join(block_reasons)}. "
                f"Switch to USDC or SOL to pay the exact bill safely."
            ),
            "recommended_switch_symbol": recommended_switch,
            "savings_by_switching_fiat": round(savings_by_switching, 2),
            "checks": checks,
        }

    if caution_reasons:
        return {
            "status": "CAUTION",
            "badge_label": "Caution — Higher Cost",
            "headline": f"Paying with {token['symbol']} works, but costs slightly more right now.",
            "explanation": (
                f"Proceed with caution: {'; '.join(caution_reasons)}. "
                f"Switching to USDC saves approximately {savings_by_switching:.2f} in local currency."
            ),
            "recommended_switch_symbol": recommended_switch,
            "savings_by_switching_fiat": round(savings_by_switching, 2),
            "checks": checks,
        }

    if is_usdc:
        headline = "Best value — direct USDC checkout with near-zero Solana network fee."
        explanation = "Merchant receives exact USDC directly with zero swap slippage."
    elif token["category"] == "rwa":
        headline = f"Verified xStock RWA ready — spend {token['symbol']} seamlessly; merchant receives exact USDC."
        explanation = (
            f"On-chain Token-2022 {token['name']} has deep liquidity and settles the merchant's exact USDC bill "
            f"via Jupiter ({swap_mode})."
        )
    else:
        headline = f"Safe & fast — spend {token['symbol']} while the merchant receives exact USDC."
        explanation = (
            f"Deep on-chain liquidity and low Jupiter {swap_mode} spread beat traditional 2.9% + $0.30 card fees."
        )

    return {
        "status": "READY",
        "badge_label": "Ready to Pay",
        "headline": headline,
        "explanation": explanation,
        "recommended_switch_symbol": recommended_switch,
        "savings_by_switching_fiat": round(savings_by_switching, 2),
        "checks": checks,
    }


def _quote_token_from_snapshot_or_live(
    *,
    token: dict[str, Any],
    currency_info: dict[str, Any],
    amount: float,
    usdc_usd: float,
    sol_usd: float,
    solana_slot: int,
    slippage_bps: int,
    live: bool,
    client: httpx.Client | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute structured `quote` and `guardrail` objects for one token."""
    fx_rate_usd_per_fiat = float(currency_info["usd_per_unit"])
    usd_equivalent = amount * fx_rate_usd_per_fiat
    usdc_settlement_amount = usd_equivalent / max(usdc_usd, 0.95)
    target_usdc_raw = max(1_000, int(round(usdc_settlement_amount * 1_000_000)))
    usdc_settlement_exact = target_usdc_raw / 1_000_000.0

    network_fee_usd = (SOLANA_BASE_FEE_LAMPORTS / 1e9) * max(sol_usd, 1.0)
    usdc_extra_cost_fiat = network_fee_usd / fx_rate_usd_per_fiat
    traditional_card_fee_usd = usd_equivalent * CARD_FEE_PERCENT + CARD_FEE_FIXED_USD
    traditional_card_fee_fiat = traditional_card_fee_usd / fx_rate_usd_per_fiat

    decimals = int(token["decimals"])
    price_usd = float(token["price_usd"])
    is_usdc = token["mint"] == USDC_MINT

    if is_usdc:
        swap_mode = "direct_usdc"
        is_live_quote = True
        input_amount_raw = str(target_usdc_raw)
        input_amount_human = round(usdc_settlement_exact, 6)
        max_input_human = input_amount_human
        output_usdc_raw = str(target_usdc_raw)
        output_usdc_human = round(usdc_settlement_exact, 6)
        price_impact_pct = 0.0
        extra_cost_usd = network_fee_usd
        route_labels = ["Direct SPL USDC Transfer"]
        context_slot = solana_slot
    else:
        raw_jup: dict[str, Any] | None = None
        swap_mode = "no_route"
        is_live_quote = False

        if live:
            try:
                swap_mode, raw_jup = fetch_jupiter_quote_live(
                    input_mint=token["mint"],
                    input_decimals=decimals,
                    input_price_usd=price_usd,
                    target_usdc_raw=target_usdc_raw,
                    usdc_usd=usdc_usd,
                    slippage_bps=slippage_bps,
                    client=client,
                )
                is_live_quote = True
            except Exception:
                # Transparent fallback to recorded live Mainnet quote if network fails
                raw_jup = None
                is_live_quote = False

        if raw_jup is not None:
            in_raw_int = int(raw_jup["inAmount"])
            out_raw_int = int(raw_jup["outAmount"])
            input_amount_raw = str(in_raw_int)
            output_usdc_raw = str(out_raw_int)
            input_amount_human = in_raw_int / (10**decimals)
            output_usdc_human = out_raw_int / 1_000_000.0

            if swap_mode == "ExactOut" and raw_jup.get("otherAmountThreshold"):
                max_input_human = int(raw_jup["otherAmountThreshold"]) / (10**decimals)
            else:
                max_input_human = input_amount_human * (1.0 + slippage_bps / 10_000.0)

            jup_impact = abs(float(raw_jup.get("priceImpactPct") or 0.0)) * 100.0
            raw_swap_usd = raw_jup.get("swapUsdValue")
            live_swap_usd = (
                float(raw_swap_usd)
                if raw_swap_usd is not None and float(raw_swap_usd) > 0
                else None
            )
            input_value_usd = (
                live_swap_usd if live_swap_usd is not None else input_amount_human * price_usd
            )
            output_value_usd = output_usdc_human * usdc_usd

            if output_usdc_human < usdc_settlement_exact * 0.90:
                # Collapsed/drained pool: reflect true value lost honestly
                ref_in_usd = max(input_value_usd, usd_equivalent)
                loss_usd = max(0.0, ref_in_usd - output_value_usd)
                loss_pct = (loss_usd / max(ref_in_usd, 1e-9)) * 100.0
                price_impact_pct = round(max(jup_impact, loss_pct), 4)
                extra_cost_usd = loss_usd + network_fee_usd
            else:
                spread_usd = max(0.0, input_value_usd - output_value_usd)
                impact_floor_usd = (jup_impact / 100.0) * usd_equivalent
                price_impact_pct = round(jup_impact, 4)
                extra_cost_usd = max(spread_usd, impact_floor_usd) + network_fee_usd

            route_labels = _extract_route_labels(raw_jup)
            context_slot = int(raw_jup.get("contextSlot") or solana_slot)
        elif not is_live_quote:
            # Deterministic snapshot-backed quote from real recorded Mainnet benchmark
            rec = token.get("recorded_quote") or {}
            swap_mode = rec.get("swap_mode") or (
                "ExactIn_fallback" if token["category"] in ("rwa", "guardrail_demo") else "ExactOut"
            )
            if swap_mode == "no_route":
                input_amount_raw = "0"
                output_usdc_raw = "0"
                input_amount_human = 0.0
                max_input_human = 0.0
                output_usdc_human = 0.0
                price_impact_pct = 100.0
                extra_cost_usd = usd_equivalent
                route_labels = []
                context_slot = solana_slot
            else:
                recovery_ratio = float(rec.get("output_recovery_ratio", 1.0))
                base_spread_pct = float(rec.get("effective_spread_pct", 0.15))
                base_impact_pct = float(rec.get("price_impact_pct", 0.05))
                reserve_usd = float(token.get("reserve_usd") or 0.0)

                # Scale dynamic AMM impact gently for larger bills relative to pool depth
                size_pressure_pct = (usd_equivalent / reserve_usd * 100.0) if reserve_usd > 0 else 100.0
                if recovery_ratio < 0.50:
                    # Drained pool like ZOTH
                    input_amount_human = usd_equivalent / max(price_usd, 1e-12)
                    input_amount_raw = str(max(1, int(round(input_amount_human * (10**decimals)))))
                    max_input_human = input_amount_human * (1.0 + slippage_bps / 10_000.0)
                    output_usdc_human = min(usdc_settlement_exact * recovery_ratio, max(reserve_usd, 0.0085))
                    output_usdc_raw = str(max(0, int(round(output_usdc_human * 1_000_000))))
                    loss_usd = max(0.0, usd_equivalent - output_usdc_human * usdc_usd)
                    price_impact_pct = round(max(base_impact_pct, (loss_usd / max(usd_equivalent, 1e-9)) * 100.0), 4)
                    extra_cost_usd = loss_usd + network_fee_usd
                else:
                    eff_spread_pct = max(base_spread_pct, min(size_pressure_pct * 0.6, 45.0))
                    input_value_usd = usd_equivalent * (1.0 + eff_spread_pct / 100.0)
                    input_amount_human = input_value_usd / max(price_usd, 1e-12)
                    input_amount_raw = str(max(1, int(round(input_amount_human * (10**decimals)))))
                    max_input_human = input_amount_human * (1.0 + slippage_bps / 10_000.0)
                    output_usdc_human = usdc_settlement_exact
                    output_usdc_raw = str(target_usdc_raw)
                    price_impact_pct = round(max(base_impact_pct, min(size_pressure_pct * 0.4, 40.0)), 4)
                    extra_cost_usd = max(0.0, input_value_usd - usd_equivalent) + network_fee_usd

                route_labels = list(rec.get("route_labels") or ["Jupiter Aggregator (Snapshot)"])
                context_slot = int(rec.get("context_slot") or solana_slot)
        else:
            # Live call succeeded in returning no_route
            input_amount_raw = "0"
            output_usdc_raw = "0"
            input_amount_human = 0.0
            max_input_human = 0.0
            output_usdc_human = 0.0
            price_impact_pct = 100.0
            extra_cost_usd = usd_equivalent
            route_labels = []
            context_slot = solana_slot

    extra_cost_fiat = extra_cost_usd / fx_rate_usd_per_fiat
    extra_cost_pct = (extra_cost_usd / max(usd_equivalent, 1e-9)) * 100.0
    total_customer_fiat = amount + extra_cost_fiat
    savings_vs_card_fiat = traditional_card_fee_fiat - extra_cost_fiat

    quote_obj = {
        "swap_mode": swap_mode,
        "is_live": is_live_quote,
        "input_amount_human": _round_token_amount(input_amount_human, decimals),
        "input_amount_raw": input_amount_raw,
        "max_input_with_slippage_human": _round_token_amount(max_input_human, decimals),
        "output_usdc_human": round(output_usdc_human, 6),
        "output_usdc_raw": output_usdc_raw,
        "price_impact_pct": round(price_impact_pct, 4),
        "extra_cost_usd": round(extra_cost_usd, 6),
        "extra_cost_fiat": round(extra_cost_fiat, 4),
        "extra_cost_pct": round(extra_cost_pct, 4),
        "total_customer_fiat": round(total_customer_fiat, 4),
        "network_fee_usd": round(network_fee_usd, 6),
        "traditional_card_fee_fiat": round(traditional_card_fee_fiat, 4),
        "savings_vs_card_fiat": round(savings_vs_card_fiat, 4),
        "route_labels": route_labels,
        "context_slot": context_slot,
    }

    guardrail_obj = _evaluate_guardrail(
        token=token,
        usd_equivalent=usd_equivalent,
        usdc_settlement_amount=usdc_settlement_exact,
        fx_rate_usd_per_fiat=fx_rate_usd_per_fiat,
        swap_mode=swap_mode,
        output_usdc_human=output_usdc_human,
        price_impact_pct=price_impact_pct,
        extra_cost_pct=extra_cost_pct,
        extra_cost_fiat=extra_cost_fiat,
        usdc_extra_cost_fiat=usdc_extra_cost_fiat,
    )
    return quote_obj, guardrail_obj


def compute_checkout_quote(
    store: CatalogStore,
    *,
    currency: str,
    amount: float,
    token_mint_or_symbol: str,
    slippage_bps: int = 50,
    live: bool = True,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Full PebblePay checkout quote response matching POST /api/quote contract."""
    snap = store.load()
    currency_info = store.find_currency(currency)
    token = store.find_token(token_mint_or_symbol)

    fx_rate_usd_per_fiat = float(currency_info["usd_per_unit"])
    usdc_usd = float(snap["usdc_usd"])
    sol_usd = float(snap["sol_usd"])
    solana_slot = int(snap["solana_slot"])

    usd_equivalent = amount * fx_rate_usd_per_fiat
    usdc_settlement_amount = usd_equivalent / max(usdc_usd, 0.95)

    quote_obj, guardrail_obj = _quote_token_from_snapshot_or_live(
        token=token,
        currency_info=currency_info,
        amount=amount,
        usdc_usd=usdc_usd,
        sol_usd=sol_usd,
        solana_slot=solana_slot,
        slippage_bps=slippage_bps,
        live=live,
        client=client,
    )

    # Compare all safe catalog tokens (fast snapshot comparison so /api/quote stays sub-second)
    candidates: list[dict[str, Any]] = []
    for cand in snap["tokens"]:
        if cand["mint"] == token["mint"]:
            cq, cg = quote_obj, guardrail_obj
        else:
            cq, cg = _quote_token_from_snapshot_or_live(
                token=cand,
                currency_info=currency_info,
                amount=amount,
                usdc_usd=usdc_usd,
                sol_usd=sol_usd,
                solana_slot=solana_slot,
                slippage_bps=slippage_bps,
                live=False,
            )
        if cg["status"] in ("READY", "CAUTION"):
            candidates.append(
                {
                    "symbol": cand["symbol"],
                    "name": cand["name"],
                    "category": cand["category"],
                    "total_customer_fiat": round(cq["total_customer_fiat"], 4),
                    "extra_cost_fiat": round(cq["extra_cost_fiat"], 4),
                    "extra_cost_pct": round(cq["extra_cost_pct"], 4),
                    "input_amount_human": cq["input_amount_human"],
                    "is_best_value": False,
                    "status": cg["status"],
                }
            )

    candidates.sort(key=lambda x: (0 if x["status"] == "READY" else 1, x["total_customer_fiat"]))
    top4 = candidates[:4]
    if top4:
        top4[0]["is_best_value"] = True

    fx_source = (
        f"CoinGecko live multi-fiat snapshot ({snap['captured_at_utc']})"
        if currency_info["code"] != "USD"
        else f"USD base + CoinGecko USDC peg ({snap['captured_at_utc']})"
    )

    return {
        "fiat": {
            "currency": currency_info["code"],
            "symbol": currency_info["symbol"],
            "amount": round(amount, 2),
            "formatted": format_fiat_amount(currency_info["code"], amount),
            "usd_equivalent": round(usd_equivalent, 4),
            "usdc_settlement_amount": round(usdc_settlement_amount, 6),
            "fx_rate_usd_per_fiat": fx_rate_usd_per_fiat,
            "fx_source": fx_source,
        },
        "token": {
            "symbol": token["symbol"],
            "name": token["name"],
            "mint": token["mint"],
            "decimals": token["decimals"],
            "category": token["category"],
            "token_program": token["token_program"],
            "price_usd": token["price_usd"],
            "reserve_usd": token["reserve_usd"],
            "volume_24h_usd": token["volume_24h_usd"],
            "change_24h_pct": token["change_24h_pct"],
        },
        "quote": quote_obj,
        "guardrail": guardrail_obj,
        "alternatives": top4,
        "attribution": dict(ATTRIBUTION),
    }
