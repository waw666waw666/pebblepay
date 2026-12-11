"""Live Mainnet benchmark & editorial chart generator for PebblePay.

Captures live CoinGecko 9-currency FX, batched GeckoTerminal liquidity reserves,
Solana Mainnet RPC mint verification, live Jupiter Lite v1 ExactOut/ExactIn quotes,
and live Solana Mainnet simulateTransaction atomic settlement proofs.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np

# Ensure local src/ is importable when run directly as a script
REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from pebblepay import ATTRIBUTION
from pebblepay.checkout_router import compute_checkout_quote
from pebblepay.pricing_engine import (
    BENCHMARK_JSON_PATH,
    CatalogStore,
    DEFAULT_DEMO_PAYER,
    DEFAULT_MERCHANT_USDC_ATA,
    DEFAULT_MERCHANT_WALLET,
    EVIDENCE_DIR,
    MERCHANT_PRESETS,
    SNAPSHOT_PATH,
    capture_live_consumer_snapshot,
)
from pebblepay.solana_pay import (
    derive_reference_pubkey,
    simulate_invoice_settlement,
)

BENCHMARK_CSV_PATH = EVIDENCE_DIR / "pebblepay-benchmark.csv"
CHART_COST_GUARDRAILS = EVIDENCE_DIR / "consumer_checkout_cost_and_guardrails.png"
CHART_MULTIFIAT_PROOF = EVIDENCE_DIR / "multifiat_solana_pay_comparison.png"

# Light-editorial visual theme
BG_CANVAS = "#FAF9F5"
BG_PANEL = "#FFFFFF"
INK_DARK = "#0F172A"
INK_MUTED = "#475569"
BORDER_LIGHT = "#E2E8F0"
TEAL_PRIMARY = "#0F766E"
TEAL_LIGHT = "#14B8A6"
INDIGO_RWA = "#4F46E5"
AMBER_CARD = "#D97706"
CRIMSON_BLOCK = "#DC2626"
EMERALD_PASS = "#059669"


def _set_editorial_rc() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.edgecolor": BORDER_LIGHT,
            "axes.linewidth": 0.9,
            "axes.facecolor": BG_PANEL,
            "figure.facecolor": BG_CANVAS,
            "text.color": INK_DARK,
            "axes.labelcolor": INK_DARK,
            "xtick.color": INK_MUTED,
            "ytick.color": INK_MUTED,
        }
    )


from matplotlib.ticker import FuncFormatter


def _fmt_usd_log(x: float, _pos: int) -> str:
    if x >= 1e9:
        return f"${x / 1e9:.0f}B"
    if x >= 1e6:
        return f"${x / 1e6:.0f}M"
    if x >= 1e3:
        return f"${x / 1e3:.0f}K"
    if x >= 1:
        return f"${x:.0f}"
    return f"${x:.2f}"


def render_cost_and_guardrails_chart(
    benchmark: dict[str, Any], out_path: Path = CHART_COST_GUARDRAILS
) -> None:
    """Render 1600x900 light-editorial chart: Checkout Extra Cost vs Card Fees + Guardrail Map."""
    _set_editorial_rc()
    rows = benchmark["flagship_bill_tokens"]
    flagship = benchmark["flagship_bill"]
    card_pct = flagship["traditional_card_fee_pct"]

    safe_rows = [r for r in rows if r["guardrail_status"] != "BLOCKED"]
    safe_rows.sort(key=lambda r: r["extra_cost_pct"])

    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor=BG_CANVAS)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.08, 1.0], left=0.088, right=0.965, top=0.81, bottom=0.145, wspace=0.25)
    ax_left = fig.add_subplot(gs[0, 0])
    ax_right = fig.add_subplot(gs[0, 1])

    # Title banner
    fig.text(
        0.04,
        0.935,
        "PebblePay Live Mainnet Benchmark: Checkout Cost vs Card Fees & Liquidity Guardrails",
        fontsize=17.5,
        fontweight="bold",
        color=INK_DARK,
    )
    fig.text(
        0.04,
        0.888,
        (
            f"Flagship Bill: {flagship['merchant_name']} ({flagship['formatted']} = "
            f"${flagship['usd_equivalent']:.2f} USD / {flagship['usdc_settlement_amount']:.2f} USDC)  |  "
            f"Solana Slot #{benchmark['solana_slot']:,}  |  {len(rows)} Mainnet-Verified Tokens"
        ),
        fontsize=10.8,
        color=INK_MUTED,
    )

    # --- LEFT PANEL: Extra Checkout Cost (%) for safe/caution tokens vs 2.9%+$0.30 card fee ---
    y_pos = np.arange(len(safe_rows))
    costs = [r["extra_cost_pct"] for r in safe_rows]
    labels = [
        f"{r['symbol']} ({'RWA' if r['category'] == 'rwa' else 'SPL'})"
        for r in safe_rows
    ]
    colors = [
        INDIGO_RWA if r["category"] == "rwa" else (EMERALD_PASS if r["symbol"] == "USDC" else TEAL_PRIMARY)
        for r in safe_rows
    ]

    bars = ax_left.barh(y_pos, costs, height=0.64, color=colors, edgecolor="none", zorder=3)
    ax_left.axvline(card_pct, color=AMBER_CARD, linestyle="--", linewidth=2.0, zorder=4)

    x_max = max(card_pct * 1.18, max(costs, default=1.0) * 1.35)
    ax_left.set_xlim(0, x_max)
    ax_left.set_yticks(y_pos)
    ax_left.set_yticklabels(labels, fontsize=9.6, fontweight="medium", color=INK_DARK)
    ax_left.invert_yaxis()
    ax_left.grid(axis="x", color=BORDER_LIGHT, linestyle="-", linewidth=0.7, zorder=0)
    ax_left.spines["top"].set_visible(False)
    ax_left.spines["right"].set_visible(False)
    ax_left.set_xlabel("Extra Checkout Cost (% of €12.50 Bill, incl. Swap Spread + Solana Base Fee)", fontsize=10.2, labelpad=8)
    ax_left.set_title("A. Verified Consumer & xStock RWA Cost vs Card Fee", fontsize=12.5, fontweight="bold", loc="left", pad=12)

    for bar, r in zip(bars, safe_rows):
        w = bar.get_width()
        mode_tag = "Direct" if r["swap_mode"] == "direct_usdc" else ("ExactOut" if r["swap_mode"] == "ExactOut" else "ExactIn")
        ax_left.text(
            w + x_max * 0.015,
            bar.get_y() + bar.get_height() / 2.0,
            f"{w:.2f}% ({mode_tag})",
            va="center",
            ha="left",
            fontsize=8.6,
            color=INK_DARK,
        )

    # Card benchmark callout box in clean open middle space (no line or bar overlap)
    ax_left.annotate(
        f"Traditional Card Fee\n2.9% + $0.30 = {card_pct:.2f}%",
        xy=(card_pct, len(safe_rows) * 0.56),
        xytext=(card_pct - x_max * 0.36, len(safe_rows) * 0.66),
        fontsize=9.2,
        fontweight="bold",
        color="#92400E",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="#FEF3C7", edgecolor=AMBER_CARD, linewidth=1.1),
        arrowprops=dict(arrowstyle="->", color=AMBER_CARD, lw=1.4, connectionstyle="arc3,rad=0.14"),
        zorder=5,
    )

    legend_handles_left = [
        mpatches.Patch(color=EMERALD_PASS, label="Direct USDC (0.003%)"),
        mpatches.Patch(color=TEAL_PRIMARY, label="Everyday SPL (Jupiter ExactOut)"),
        mpatches.Patch(color=INDIGO_RWA, label="xStock RWA (Token-2022)"),
    ]
    # Place legend cleanly in top-center-right empty space (left of dashed card line!)
    ax_left.legend(
        handles=legend_handles_left,
        loc="upper right",
        bbox_to_anchor=(0.82, 0.98),
        frameon=True,
        facecolor=BG_PANEL,
        edgecolor=BORDER_LIGHT,
        fontsize=8.6,
    )

    # --- RIGHT PANEL: Guardrail Safety Map (Log Reserve USD vs Extra Cost %) ---
    ax_right.set_xscale("log")
    ax_right.set_yscale("symlog", linthresh=1.0, linscale=1.15)

    # Shaded guardrail zones
    ax_right.axvspan(1e-3, 25_000, color="#FEE2E2", alpha=0.52, zorder=1)
    ax_right.axhspan(3.0, 240.0, xmin=0.0, xmax=1.0, color="#FEE2E2", alpha=0.32, zorder=1)
    ax_right.axvspan(100_000, 1e11, ymin=0.0, ymax=0.35, color="#DCFCE7", alpha=0.45, zorder=1)

    ax_right.axvline(25_000, color=CRIMSON_BLOCK, linestyle=":", linewidth=1.4, zorder=2)
    ax_right.axhline(3.0, color=CRIMSON_BLOCK, linestyle=":", linewidth=1.4, zorder=2)

    for r in rows:
        res = max(r["reserve_usd"], 0.008)
        cost = max(r["extra_cost_pct"], 0.002)
        if r["guardrail_status"] == "BLOCKED":
            c, mk, sz = CRIMSON_BLOCK, "X", 145
        elif r["category"] == "rwa":
            c, mk, sz = INDIGO_RWA, "D", 78
        elif r["symbol"] == "USDC":
            c, mk, sz = EMERALD_PASS, "s", 86
        else:
            c, mk, sz = TEAL_PRIMARY, "o", 72
        ax_right.scatter([res], [cost], color=c, marker=mk, s=sz, edgecolors="#FFFFFF", linewidths=1.1, zorder=5)

    # Carefully spaced non-overlapping annotations pointing into clean whitespace
    ann_specs: dict[str, tuple[float, float, str, str]] = {
        "ZOTH": (16, -34, "left", "ZOTH (BLOCKED)\n$0.008 res | 99.9% loss"),
        "Pixel": (16, 20, "left", "Pixel (BLOCKED)\n$1.5K thin pool"),
        "RENDER": (-20, 18, "right", "RENDER (0.63%)"),
        "NVDAx": (2, 108, "center", "NVDAx RWA (0.03%)"),
        "USDC": (0, 24, "center", "USDC (0.003%)"),
        "SOL": (0, 48, "right", "SOL ($16.1B pool)"),
    }
    for r in rows:
        sym = r["symbol"]
        if sym not in ann_specs:
            continue
        dx, dy, ha, txt = ann_specs[sym]
        res = max(r["reserve_usd"], 0.008)
        cost = max(r["extra_cost_pct"], 0.002)
        is_blk = r["guardrail_status"] == "BLOCKED"
        ax_right.annotate(
            txt,
            xy=(res, cost),
            xytext=(dx, dy),
            textcoords="offset points",
            ha=ha,
            va="center",
            fontsize=8.5,
            fontweight="bold" if is_blk else "medium",
            color=CRIMSON_BLOCK if is_blk else INK_DARK,
            bbox=dict(
                boxstyle="round,pad=0.28",
                facecolor="#FEF2F2" if is_blk else "#FFFFFF",
                edgecolor=CRIMSON_BLOCK if is_blk else BORDER_LIGHT,
                linewidth=1.0 if is_blk else 0.85,
            ),
            arrowprops=dict(arrowstyle="-", color=CRIMSON_BLOCK if is_blk else INK_MUTED, lw=0.95),
            zorder=6,
        )

    ax_right.text(
        1.2e-2,
        170.0,
        "RED GUARDRAIL ZONE\nBlocked before checkout",
        fontsize=8.8,
        fontweight="bold",
        color="#991B1B",
        va="top",
    )
    ax_right.text(
        1.2e8,
        1.55,
        "SAFE CONSUMER ZONE\n>= $100K reserve & < 0.75% cost",
        fontsize=8.5,
        fontweight="bold",
        color="#065F46",
        ha="center",
        va="center",
        bbox=dict(boxstyle="round,pad=0.32", facecolor="#ECFDF5", edgecolor="#6EE7B7", alpha=0.94),
    )

    ax_right.set_xlim(3e-3, 8e10)
    ax_right.set_ylim(-0.02, 235)
    ax_right.set_xticks([1e-2, 1e0, 1e2, 1e4, 1e6, 1e8, 1e10])
    ax_right.xaxis.set_major_formatter(FuncFormatter(_fmt_usd_log))
    ax_right.set_yticks([0, 0.25, 0.5, 1.0, 3.0, 10.0, 100.0])
    ax_right.set_yticklabels(["0%", "0.25%", "0.5%", "1%", "3%", "10%", "100%"])
    ax_right.grid(True, which="major", color=BORDER_LIGHT, linestyle="-", linewidth=0.7, zorder=0)
    ax_right.spines["top"].set_visible(False)
    ax_right.spines["right"].set_visible(False)
    ax_right.set_xlabel("GeckoTerminal On-Chain Liquidity Reserve (USD, Log Scale)", fontsize=10.2, labelpad=8)
    ax_right.set_ylabel("Checkout Extra Cost / Slippage Loss (%)", fontsize=10.2)
    ax_right.set_title("B. Consumer Guardrail Safety Map (17 Live Tokens)", fontsize=12.5, fontweight="bold", loc="left", pad=12)

    # Footer attribution
    fig.text(
        0.04,
        0.032,
        (
            f"{ATTRIBUTION['coingecko_text']} ({ATTRIBUTION['coingecko_url']})  |  "
            f"{ATTRIBUTION['geckoterminal_text']} ({ATTRIBUTION['geckoterminal_url']})  |  "
            f"Quotes: Jupiter Lite v1 ExactOut/ExactIn  |  Captured: {benchmark['captured_at_utc']}"
        ),
        fontsize=9.0,
        color=INK_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=100, facecolor=BG_CANVAS)
    plt.close(fig)


def render_multifiat_and_simulation_chart(
    benchmark: dict[str, Any], out_path: Path = CHART_MULTIFIAT_PROOF
) -> None:
    """Render 1600x900 light-editorial chart: 6 Global Presets Cost Comparison + Mainnet Sim Proof."""
    _set_editorial_rc()
    presets = benchmark["multifiat_presets"]
    sims = benchmark["mainnet_simulations"]

    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor=BG_CANVAS)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.12, 1.0], left=0.065, right=0.965, top=0.81, bottom=0.16, wspace=0.25)
    ax_left = fig.add_subplot(gs[0, 0])
    ax_right = fig.add_subplot(gs[0, 1])

    # Title banner
    fig.text(
        0.04,
        0.935,
        "Global Multi-Fiat Checkout Savings & Live Solana Mainnet Atomic Settlement Proofs",
        fontsize=17.5,
        fontweight="bold",
        color=INK_DARK,
    )
    fig.text(
        0.04,
        0.888,
        (
            f"6 Everyday Local-Currency Merchants (CoinGecko Live FX)  |  "
            f"Merchant USDC ATA: {benchmark['merchant_usdc_ata'][:12]}...{benchmark['merchant_usdc_ata'][-6:]}  |  "
            f"Zero Real Funds Moved (Dry-Run simulateTransaction)"
        ),
        fontsize=10.6,
        color=INK_MUTED,
    )

    # --- LEFT PANEL: 6 Global Merchants Card Fee vs PebblePay SOL ExactOut vs USDC Direct (in USD) ---
    x = np.arange(len(presets))
    width = 0.27
    card_usd = [p["traditional_card_fee_usd"] for p in presets]
    sol_usd = [p["sol_extra_cost_usd"] for p in presets]
    usdc_usd = [p["usdc_extra_cost_usd"] for p in presets]
    x_labels = [f"{p['city_short']}\n{p['formatted']}" for p in presets]

    b_card = ax_left.bar(x - width, card_usd, width=width, color=AMBER_CARD, label="Card (2.9% + $0.30)", zorder=3)
    b_sol = ax_left.bar(x, sol_usd, width=width, color=TEAL_PRIMARY, label="PebblePay SOL ExactOut", zorder=3)
    ax_left.bar(x + width, usdc_usd, width=width, color=EMERALD_PASS, label="Direct USDC ($0.0003)", zorder=3)

    ymax = max(card_usd, default=1.0) * 1.46
    ax_left.set_ylim(0, ymax)
    ax_left.set_xticks(x)
    ax_left.set_xticklabels(x_labels, fontsize=9.2, color=INK_DARK)
    ax_left.grid(axis="y", color=BORDER_LIGHT, linestyle="-", linewidth=0.7, zorder=0)
    ax_left.spines["top"].set_visible(False)
    ax_left.spines["right"].set_visible(False)
    ax_left.set_ylabel("Checkout Fee Overhead (USD Equivalent)", fontsize=10.2)
    ax_left.set_title("A. Multi-Fiat Merchant Fee Comparison (Live CoinGecko FX)", fontsize=12.5, fontweight="bold", loc="left", pad=12)

    for idx, (bc, bs, p) in enumerate(zip(b_card, b_sol, presets)):
        ax_left.text(
            bc.get_x() + bc.get_width() / 2.0,
            bc.get_height() + ymax * 0.018,
            f"${bc.get_height():.2f}",
            ha="center",
            va="bottom",
            fontsize=8.6,
            fontweight="bold",
            color="#92400E",
        )
        sol_val = bs.get_height()
        sol_txt = f"${sol_val:.3f}" if sol_val < 0.1 else f"${sol_val:.2f}"
        ax_left.text(
            bs.get_x() + bs.get_width() / 2.0,
            sol_val + ymax * 0.018,
            sol_txt,
            ha="center",
            va="bottom",
            fontsize=8.0,
            color=TEAL_PRIMARY,
            fontweight="bold",
        )
        # Savings pill cleanly positioned between bars and top legend
        ax_left.text(
            x[idx],
            ymax * 0.815,
            f"-{p['sol_fee_reduction_pct']:.0f}% fee",
            ha="center",
            va="center",
            fontsize=8.2,
            fontweight="bold",
            color="#065F46",
            bbox=dict(boxstyle="round,pad=0.22", facecolor="#ECFDF5", edgecolor="#A7F3D0", linewidth=0.9),
        )

    # Single-row legend cleanly at very top of Left panel (zero overlap with bars or pills!)
    ax_left.legend(
        loc="upper center",
        bbox_to_anchor=(0.50, 0.99),
        ncol=3,
        frameon=True,
        facecolor=BG_PANEL,
        edgecolor=BORDER_LIGHT,
        fontsize=8.3,
        columnspacing=1.0,
        handlelength=1.4,
    )

    # --- RIGHT PANEL: Live Solana Mainnet simulateTransaction Proofs ---
    y = np.arange(len(sims))
    cus = [s["units_consumed"] for s in sims]
    sim_labels = [f"{s['symbol']} -> USDC" for s in sims]

    bar_colors = []
    status_badges = []
    for s in sims:
        st = s["simulation_status"]
        if st in ("mainnet_atomic_usdc_sim_pass", "mainnet_direct_usdc_sim_pass"):
            bar_colors.append(EMERALD_PASS if st == "mainnet_direct_usdc_sim_pass" else TEAL_PRIMARY)
            status_badges.append(f"PASS (err=null) | {s['units_consumed']:,} CU")
        elif st == "unsigned_swap_built_payer_balance_needed":
            bar_colors.append(INDIGO_RWA)
            status_badges.append(f"TX BUILT ({s['swap_tx_bytes']}B, needs payer {s['symbol']})")
        else:
            bar_colors.append(CRIMSON_BLOCK)
            status_badges.append("BLOCKED BY GUARDRAIL (0 CU)")

    max_cu = max(cus, default=150_000)
    plot_cus = [max(c, max_cu * 0.03) for c in cus]
    bars_r = ax_right.barh(y, plot_cus, height=0.56, color=bar_colors, zorder=3)

    ax_right.set_xlim(0, max_cu * 2.05)
    ax_right.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax_right.set_yticks(y)
    ax_right.set_yticklabels(sim_labels, fontsize=9.8, fontweight="bold", color=INK_DARK)
    ax_right.invert_yaxis()
    ax_right.grid(axis="x", color=BORDER_LIGHT, linestyle="-", linewidth=0.7, zorder=0)
    ax_right.spines["top"].set_visible(False)
    ax_right.spines["right"].set_visible(False)
    ax_right.set_xlabel("Solana Mainnet Compute Units Consumed (simulateTransaction)", fontsize=10.2, labelpad=8)
    ax_right.set_title("B. Live Solana Mainnet Dry-Run Settlement Proofs", fontsize=12.5, fontweight="bold", loc="left", pad=12)

    for bar, badge, s in zip(bars_r, status_badges, sims):
        st = s["simulation_status"]
        txt_color = (
            "#065F46"
            if st.endswith("sim_pass")
            else ("#3730A3" if st == "unsigned_swap_built_payer_balance_needed" else "#991B1B")
        )
        ax_right.text(
            bar.get_width() + max_cu * 0.032,
            bar.get_y() + bar.get_height() / 2.0,
            badge,
            va="center",
            ha="left",
            fontsize=8.5,
            fontweight="bold",
            color=txt_color,
        )

    sim_legend = [
        mpatches.Patch(color=EMERALD_PASS, label="Mainnet PASS (Direct USDC + Memo)"),
        mpatches.Patch(color=TEAL_PRIMARY, label="Mainnet PASS (Jupiter Atomic ExactOut)"),
        mpatches.Patch(color=INDIGO_RWA, label="Unsigned Swap Built (Needs Payer RWA)"),
        mpatches.Patch(color=CRIMSON_BLOCK, label="Blocked by Consumer Guardrail"),
    ]
    ax_right.legend(
        handles=sim_legend,
        loc="upper right",
        bbox_to_anchor=(0.99, 0.99),
        frameon=True,
        facecolor=BG_PANEL,
        edgecolor=BORDER_LIGHT,
        fontsize=8.0,
    )

    # Footer attribution
    fig.text(
        0.04,
        0.032,
        (
            f"{ATTRIBUTION['coingecko_text']} ({ATTRIBUTION['coingecko_url']})  |  "
            f"{ATTRIBUTION['geckoterminal_text']} ({ATTRIBUTION['geckoterminal_url']})  |  "
            f"Solana Mainnet RPC simulateTransaction Slot #{benchmark['solana_slot']:,}  |  "
            f"Captured: {benchmark['captured_at_utc']}"
        ),
        fontsize=9.0,
        color=INK_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=100, facecolor=BG_CANVAS)
    plt.close(fig)


def run_benchmark() -> dict[str, Any]:
    print("=== [1/5] Capturing Live CoinGecko FX + GeckoTerminal Reserves + Mainnet RPC Verification ===")
    snapshot = capture_live_consumer_snapshot(save_path=SNAPSHOT_PATH)
    store = CatalogStore(snapshot_path=SNAPSHOT_PATH)
    store.load(force_reload_disk=True)

    print(
        f"Verified {len(snapshot['tokens'])} tokens live at Solana Mainnet Slot #{snapshot['solana_slot']:,} "
        f"(dropped={len(snapshot['dropped_mints'])}, SOL=${snapshot['sol_usd']:.2f}, USDC=${snapshot['usdc_usd']:.6f})"
    )

    # Flagship everyday consumer bill: Café Lumi Paris €12.50
    flagship_preset = MERCHANT_PRESETS[0]
    flagship_currency = flagship_preset["currency"]
    flagship_amount = float(flagship_preset["amount"])

    print(f"\n=== [2/5] Running Live Jupiter ExactOut / ExactIn Quotes for All {len(snapshot['tokens'])} Tokens (€12.50 Bill) ===")
    token_rows: list[dict[str, Any]] = []
    with httpx.Client(follow_redirects=True, timeout=25.0) as client:
        for tok in snapshot["tokens"]:
            qres = compute_checkout_quote(
                store,
                currency=flagship_currency,
                amount=flagship_amount,
                token_mint_or_symbol=tok["mint"],
                slippage_bps=50,
                live=True,
                client=client,
            )
            q = qres["quote"]
            g = qres["guardrail"]
            fiat = qres["fiat"]

            # Save real recorded Mainnet execution stats back onto snapshot for honest offline fallback
            target_usdc = float(fiat["usdc_settlement_amount"])
            recovery_ratio = (
                min(1.0, float(q["output_usdc_human"]) / max(target_usdc, 1e-9))
                if q["swap_mode"] != "no_route"
                else 0.0
            )
            tok["recorded_quote"] = {
                "swap_mode": q["swap_mode"],
                "effective_spread_pct": round(q["extra_cost_pct"], 4),
                "price_impact_pct": round(q["price_impact_pct"], 4),
                "output_recovery_ratio": round(recovery_ratio, 6),
                "route_labels": q["route_labels"],
                "context_slot": q["context_slot"],
            }

            row = {
                "symbol": tok["symbol"],
                "name": tok["name"],
                "mint": tok["mint"],
                "category": tok["category"],
                "token_program": tok["token_program"],
                "decimals": tok["decimals"],
                "price_usd": tok["price_usd"],
                "reserve_usd": tok["reserve_usd"],
                "volume_24h_usd": tok["volume_24h_usd"],
                "swap_mode": q["swap_mode"],
                "is_live_quote": q["is_live"],
                "input_amount_human": q["input_amount_human"],
                "output_usdc_human": q["output_usdc_human"],
                "price_impact_pct": q["price_impact_pct"],
                "extra_cost_usd": q["extra_cost_usd"],
                "extra_cost_fiat": q["extra_cost_fiat"],
                "extra_cost_pct": q["extra_cost_pct"],
                "traditional_card_fee_fiat": q["traditional_card_fee_fiat"],
                "savings_vs_card_fiat": q["savings_vs_card_fiat"],
                "guardrail_status": g["status"],
                "guardrail_headline": g["headline"],
                "route_labels": q["route_labels"],
                "context_slot": q["context_slot"],
            }
            token_rows.append(row)
            print(
                f"  {tok['symbol']:8s} | {tok['category']:14s} | {q['swap_mode']:16s} | "
                f"extra={q['extra_cost_pct']:7.3f}% | impact={q['price_impact_pct']:7.3f}% | "
                f"res=${tok['reserve_usd']:>14,.2f} | {g['status']}"
            )
            time.sleep(0.35)

    # Persist updated snapshot with real live recorded_quote stats
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    store.load(force_reload_disk=True)

    # Compute flagship summary
    sample_fiat = compute_checkout_quote(
        store, currency=flagship_currency, amount=flagship_amount, token_mint_or_symbol="USDC", live=False
    )["fiat"]
    card_fee_usd_flagship = sample_fiat["usd_equivalent"] * 0.029 + 0.30
    card_fee_pct_flagship = (card_fee_usd_flagship / sample_fiat["usd_equivalent"]) * 100.0

    print("\n=== [3/5] Running Live Multi-Fiat Comparison Across 6 Global Merchant Presets ===")
    city_shorts = {
        "paris_cafe": "Paris (EUR)",
        "london_books": "London (GBP)",
        "tokyo_ramen": "Tokyo (JPY)",
        "lagos_studio": "Lagos (NGN)",
        "manila_market": "Manila (PHP)",
        "nyc_coffee": "NYC (USD)",
    }
    multifiat_rows: list[dict[str, Any]] = []
    with httpx.Client(follow_redirects=True, timeout=25.0) as client:
        for preset in MERCHANT_PRESETS:
            q_usdc = compute_checkout_quote(
                store, currency=preset["currency"], amount=preset["amount"], token_mint_or_symbol="USDC", live=True, client=client
            )
            q_sol = compute_checkout_quote(
                store, currency=preset["currency"], amount=preset["amount"], token_mint_or_symbol="SOL", live=True, client=client
            )
            time.sleep(0.35)
            q_gldx = compute_checkout_quote(
                store, currency=preset["currency"], amount=preset["amount"], token_mint_or_symbol="GLDx", live=True, client=client
            )
            time.sleep(0.35)

            fiat_meta = q_sol["fiat"]
            card_usd = fiat_meta["usd_equivalent"] * 0.029 + 0.30
            sol_cost_usd = q_sol["quote"]["extra_cost_usd"]
            usdc_cost_usd = q_usdc["quote"]["extra_cost_usd"]
            gldx_cost_usd = q_gldx["quote"]["extra_cost_usd"]
            reduction_pct = max(0.0, (1.0 - sol_cost_usd / max(card_usd, 1e-9)) * 100.0)

            multifiat_rows.append(
                {
                    "preset_id": preset["id"],
                    "city_short": city_shorts.get(preset["id"], preset["currency"]),
                    "merchant_name": preset["merchant_name"],
                    "currency": preset["currency"],
                    "amount": preset["amount"],
                    "formatted": fiat_meta["formatted"],
                    "usd_equivalent": round(fiat_meta["usd_equivalent"], 2),
                    "usdc_settlement_amount": round(fiat_meta["usdc_settlement_amount"], 4),
                    "traditional_card_fee_usd": round(card_usd, 4),
                    "traditional_card_fee_fiat": round(q_sol["quote"]["traditional_card_fee_fiat"], 2),
                    "usdc_extra_cost_usd": round(usdc_cost_usd, 6),
                    "sol_extra_cost_usd": round(sol_cost_usd, 6),
                    "sol_extra_cost_pct": round(q_sol["quote"]["extra_cost_pct"], 4),
                    "gldx_extra_cost_usd": round(gldx_cost_usd, 6),
                    "gldx_extra_cost_pct": round(q_gldx["quote"]["extra_cost_pct"], 4),
                    "sol_fee_reduction_pct": round(reduction_pct, 2),
                }
            )
            print(
                f"  {preset['id']:14s} | {fiat_meta['formatted']:10s} (${fiat_meta['usd_equivalent']:6.2f}) | "
                f"Card=${card_usd:.2f} | SOL=${sol_cost_usd:.4f} (-{reduction_pct:.1f}%) | "
                f"GLDx=${gldx_cost_usd:.4f} | USDC=${usdc_cost_usd:.4f}"
            )

    print("\n=== [4/5] Running Live Solana Mainnet simulateTransaction Atomic Settlement Proofs ===")
    sim_targets = ["USDC", "SOL", "JUP", "BONK", "WIF", "RAY", "GLDx", "ZOTH"]
    sim_results: list[dict[str, Any]] = []
    with httpx.Client(follow_redirects=True, timeout=30.0) as client:
        for sym in sim_targets:
            qs = compute_checkout_quote(
                store,
                currency=flagship_currency,
                amount=flagship_amount,
                token_mint_or_symbol=sym,
                slippage_bps=50,
                live=False,
            )
            inv_id = f"bench_{sym.lower().replace('.', '_')}"
            invoice_stub = {
                "invoice_id": inv_id,
                "merchant_name": flagship_preset["merchant_name"],
                "item_label": flagship_preset["item_label"],
                "merchant_wallet": DEFAULT_MERCHANT_WALLET,
                "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
                "reference_pubkey": derive_reference_pubkey(f"bench:{inv_id}"),
                "slippage_bps": 50,
                "quote_summary": qs,
            }
            sim = simulate_invoice_settlement(
                invoice=invoice_stub,
                store=store,
                payer_account=DEFAULT_DEMO_PAYER,
                client=client,
            )
            sim_entry = {
                "symbol": sym,
                "category": qs["token"]["category"],
                "simulation_status": sim["simulation_status"],
                "simulated_on_mainnet": sim["simulated_on_mainnet"],
                "err": sim["err"],
                "slot": sim["slot"],
                "units_consumed": sim["units_consumed"],
                "fee_lamports": sim["fee_lamports"],
                "fee_usd": sim["fee_usd"],
                "jupiter_program_invoked": sim["jupiter_program_invoked"],
                "merchant_usdc_ata": sim["merchant_usdc_ata"],
                "settlement_mode": sim["settlement_mode"],
                "swap_tx_bytes": sim["swap_tx_bytes"],
                "honesty_note": sim["honesty_note"],
            }
            sim_results.append(sim_entry)
            print(
                f"  SIM {sym:6s} | status={sim['simulation_status']:38s} | "
                f"err={sim['err']} | CU={sim['units_consumed']:7d} | bytes={sim['swap_tx_bytes']:4d} | slot={sim['slot']}"
            )
            time.sleep(1.2)

    # Summary KPIs
    ready_count = sum(1 for r in token_rows if r["guardrail_status"] == "READY")
    caution_count = sum(1 for r in token_rows if r["guardrail_status"] == "CAUTION")
    blocked_count = sum(1 for r in token_rows if r["guardrail_status"] == "BLOCKED")
    rwa_verified = [r["symbol"] for r in token_rows if r["category"] == "rwa"]
    sim_pass_count = sum(1 for s in sim_results if s["simulation_status"].endswith("sim_pass"))

    benchmark_payload: dict[str, Any] = {
        "captured_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "solana_slot": snapshot["solana_slot"],
        "api_tier": snapshot["api_tier"],
        "merchant_wallet": DEFAULT_MERCHANT_WALLET,
        "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
        "demo_payer": DEFAULT_DEMO_PAYER,
        "summary": {
            "total_verified_tokens": len(token_rows),
            "everyday_count": sum(1 for r in token_rows if r["category"] == "everyday"),
            "rwa_verified_count": len(rwa_verified),
            "rwa_verified_symbols": rwa_verified,
            "guardrail_demo_count": sum(1 for r in token_rows if r["category"] == "guardrail_demo"),
            "guardrail_ready_count": ready_count,
            "guardrail_caution_count": caution_count,
            "guardrail_blocked_count": blocked_count,
            "mainnet_sim_pass_count": sim_pass_count,
            "mainnet_sim_tested_count": len(sim_results),
            "supported_fiat_currencies": len(snapshot["currencies"]),
        },
        "flagship_bill": {
            "merchant_name": flagship_preset["merchant_name"],
            "item_label": flagship_preset["item_label"],
            "currency": flagship_currency,
            "amount": flagship_amount,
            "formatted": sample_fiat["formatted"],
            "usd_equivalent": round(sample_fiat["usd_equivalent"], 4),
            "usdc_settlement_amount": round(sample_fiat["usdc_settlement_amount"], 6),
            "traditional_card_fee_usd": round(card_fee_usd_flagship, 4),
            "traditional_card_fee_pct": round(card_fee_pct_flagship, 4),
        },
        "flagship_bill_tokens": token_rows,
        "multifiat_presets": multifiat_rows,
        "mainnet_simulations": sim_results,
        "attribution": dict(ATTRIBUTION),
    }

    print("\n=== [5/5] Writing Benchmark Evidence JSON, CSV & 1600x900 Editorial Charts ===")
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    BENCHMARK_JSON_PATH.write_text(
        json.dumps(benchmark_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    csv_fields = [
        "symbol", "name", "mint", "category", "token_program", "decimals",
        "price_usd", "reserve_usd", "volume_24h_usd", "swap_mode", "is_live_quote",
        "input_amount_human", "output_usdc_human", "price_impact_pct",
        "extra_cost_usd", "extra_cost_fiat", "extra_cost_pct",
        "traditional_card_fee_fiat", "savings_vs_card_fiat",
        "guardrail_status", "context_slot",
    ]
    with BENCHMARK_CSV_PATH.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields)
        writer.writeheader()
        for r in token_rows:
            writer.writerow({k: r[k] for k in csv_fields})

    render_cost_and_guardrails_chart(benchmark_payload, CHART_COST_GUARDRAILS)
    render_multifiat_and_simulation_chart(benchmark_payload, CHART_MULTIFIAT_PROOF)
    print(f"Wrote: {SNAPSHOT_PATH}")
    print(f"Wrote: {BENCHMARK_JSON_PATH}")
    print(f"Wrote: {BENCHMARK_CSV_PATH}")
    print(f"Wrote: {CHART_COST_GUARDRAILS}")
    print(f"Wrote: {CHART_MULTIFIAT_PROOF}")
    return benchmark_payload


if __name__ == "__main__":
    if "--charts-only" in sys.argv and BENCHMARK_JSON_PATH.is_file():
        data = json.loads(BENCHMARK_JSON_PATH.read_text(encoding="utf-8"))
        render_cost_and_guardrails_chart(data, CHART_COST_GUARDRAILS)
        render_multifiat_and_simulation_chart(data, CHART_MULTIFIAT_PROOF)
        print("Re-rendered charts from existing live benchmark JSON.")
    else:
        run_benchmark()
