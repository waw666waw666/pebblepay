"""Offline-deterministic test suite for PebblePay backend, QR encoder, guardrails, and Solana Pay."""

from __future__ import annotations

import base64
import json
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from pebblepay import ATTRIBUTION
from pebblepay import qr_svg
from pebblepay.api import InvoiceStore, create_app
from pebblepay.pricing_engine import (
    CatalogStore,
    DEFAULT_DEMO_PAYER,
    DEFAULT_MERCHANT_USDC_ATA,
    DEFAULT_MERCHANT_WALLET,
    SNAPSHOT_PATH,
    SPL_TOKEN_PROGRAM,
    SUPPORTED_CURRENCY_CODES,
    TOKEN_2022_PROGRAM,
    USDC_MINT,
    detect_coingecko_tier,
)
from pebblepay.solana_pay import (
    JUPITER_V6_PROGRAM_ID,
    b58decode,
    b58encode,
    build_unsigned_usdc_memo_tx_b64,
    derive_reference_pubkey,
    is_valid_solana_pubkey,
)


def _build_fixture_snapshot(tmp_path: Path) -> Path:
    """Use recorded live snapshot if present, otherwise a deterministic fixture matching schema."""
    if SNAPSHOT_PATH.is_file():
        return SNAPSHOT_PATH
    fixture = {
        "captured_at_utc": "2026-12-04T03:00:00Z",
        "solana_slot": 477218500,
        "api_tier": "public_zero_key",
        "sol_usd": 68.49,
        "usdc_usd": 0.9991,
        "currencies": [
            {"code": "USD", "symbol": "$", "name": "US Dollar", "usd_per_unit": 1.0, "units_per_usd": 1.0, "sample_amount": 9.5},
            {"code": "EUR", "symbol": "€", "name": "Euro", "usd_per_unit": 1.081, "units_per_usd": 0.925, "sample_amount": 12.5},
            {"code": "GBP", "symbol": "£", "name": "British Pound", "usd_per_unit": 1.296, "units_per_usd": 0.7716, "sample_amount": 18.0},
            {"code": "CAD", "symbol": "C$", "name": "Canadian Dollar", "usd_per_unit": 0.699, "units_per_usd": 1.4306, "sample_amount": 16.0},
            {"code": "AUD", "symbol": "A$", "name": "Australian Dollar", "usd_per_unit": 0.662, "units_per_usd": 1.5106, "sample_amount": 19.0},
            {"code": "JPY", "symbol": "¥", "name": "Japanese Yen", "usd_per_unit": 0.00622, "units_per_usd": 160.77, "sample_amount": 1800.0},
            {"code": "MYR", "symbol": "RM", "name": "Malaysian Ringgit", "usd_per_unit": 0.239, "units_per_usd": 4.184, "sample_amount": 45.0},
            {"code": "NGN", "symbol": "₦", "name": "Nigerian Naira", "usd_per_unit": 0.000737, "units_per_usd": 1356.85, "sample_amount": 25000.0},
            {"code": "PHP", "symbol": "₱", "name": "Philippine Peso", "usd_per_unit": 0.01561, "units_per_usd": 64.06, "sample_amount": 850.0},
        ],
        "presets": [
            {
                "id": "paris_cafe",
                "merchant_name": "Café Lumi",
                "item_label": "2x Flat White + Almond Croissant",
                "currency": "EUR",
                "amount": 12.5,
                "merchant_wallet": DEFAULT_MERCHANT_WALLET,
                "merchant_usdc_ata": DEFAULT_MERCHANT_USDC_ATA,
            }
        ],
        "tokens": [
            {
                "symbol": "USDC", "name": "USD Coin", "mint": USDC_MINT, "decimals": 6,
                "category": "everyday", "token_program": "spl", "coingecko_id": "usd-coin",
                "price_usd": 0.9991, "change_24h_pct": 0.0, "reserve_usd": 304000000.0,
                "volume_24h_usd": 1146000000.0, "on_chain_verified": True, "default_verdict_hint": "READY",
                "recorded_quote": {"swap_mode": "direct_usdc", "effective_spread_pct": 0.003, "price_impact_pct": 0.0, "output_recovery_ratio": 1.0, "route_labels": ["Direct SPL USDC Transfer"], "context_slot": 477218500},
            },
            {
                "symbol": "SOL", "name": "Solana", "mint": "So11111111111111111111111111111111111111112", "decimals": 9,
                "category": "everyday", "token_program": "spl", "coingecko_id": "solana",
                "price_usd": 68.49, "change_24h_pct": 1.2, "reserve_usd": 16088000000.0,
                "volume_24h_usd": 2858000000.0, "on_chain_verified": True, "default_verdict_hint": "READY",
                "recorded_quote": {"swap_mode": "ExactOut", "effective_spread_pct": 0.08, "price_impact_pct": 0.019, "output_recovery_ratio": 1.0, "route_labels": ["Whirlpool"], "context_slot": 477218500},
            },
            {
                "symbol": "JUP", "name": "Jupiter", "mint": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", "decimals": 6,
                "category": "everyday", "token_program": "spl", "coingecko_id": "jupiter-exchange-solana",
                "price_usd": 0.234, "change_24h_pct": -0.5, "reserve_usd": 3255000.0,
                "volume_24h_usd": 8264000.0, "on_chain_verified": True, "default_verdict_hint": "READY",
                "recorded_quote": {"swap_mode": "ExactOut", "effective_spread_pct": 0.12, "price_impact_pct": 0.03, "output_recovery_ratio": 1.0, "route_labels": ["Meteora DLMM"], "context_slot": 477218500},
            },
            {
                "symbol": "GLDx", "name": "Gold xStock", "mint": "Xsv9hRk1z5ystj9MhnA7Lq4vjSsLwzL2nxrwmwtD3re", "decimals": 8,
                "category": "rwa", "token_program": "token2022", "coingecko_id": "gold-xstock",
                "price_usd": 338.76, "change_24h_pct": 0.4, "reserve_usd": 875577.0,
                "volume_24h_usd": 5923502.0, "on_chain_verified": True, "default_verdict_hint": "READY",
                "recorded_quote": {"swap_mode": "ExactIn_fallback", "effective_spread_pct": 0.14, "price_impact_pct": 0.02, "output_recovery_ratio": 1.0, "route_labels": ["Whirlpool"], "context_slot": 477218500},
            },
            {
                "symbol": "NVDAx", "name": "NVIDIA xStock", "mint": "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh", "decimals": 8,
                "category": "rwa", "token_program": "token2022", "coingecko_id": "nvidia-xstock",
                "price_usd": 146.68, "change_24h_pct": 1.1, "reserve_usd": 4367104.0,
                "volume_24h_usd": 15680685.0, "on_chain_verified": True, "default_verdict_hint": "READY",
                "recorded_quote": {"swap_mode": "ExactIn_fallback", "effective_spread_pct": 0.11, "price_impact_pct": 0.01, "output_recovery_ratio": 1.0, "route_labels": ["Whirlpool"], "context_slot": 477218500},
            },
            {
                "symbol": "Pixel", "name": "Tolys dog (Thin Pool Guardrail Demo)",
                "mint": "AmwfTUgQ7w4BDiJFPZqapCFZJJP6z87Ruuh6HHDjpump", "decimals": 6,
                "category": "guardrail_demo", "token_program": "token2022", "coingecko_id": None,
                "price_usd": 0.00000205, "change_24h_pct": 0.0, "reserve_usd": 1544.52,
                "volume_24h_usd": 119303.0, "on_chain_verified": True, "default_verdict_hint": "BLOCKED",
                "recorded_quote": {"swap_mode": "ExactIn_fallback", "effective_spread_pct": 2.4, "price_impact_pct": 1.8, "output_recovery_ratio": 0.985, "route_labels": ["Pump.fun Amm"], "context_slot": 477218500},
            },
            {
                "symbol": "ZOTH", "name": "Zoth (Drained Pool Trap Guardrail Demo)",
                "mint": "J1LWmqu9RAYFoHUoVWvnagK2nqfA9HDXxqP8XuThXGLT", "decimals": 6,
                "category": "guardrail_demo", "token_program": "spl", "coingecko_id": None,
                "price_usd": 0.000003905, "change_24h_pct": 0.0, "reserve_usd": 0.0083,
                "volume_24h_usd": 11987224.0, "on_chain_verified": True, "default_verdict_hint": "BLOCKED",
                "recorded_quote": {"swap_mode": "ExactIn_fallback", "effective_spread_pct": 99.94, "price_impact_pct": 99.94, "output_recovery_ratio": 0.00063, "route_labels": ["Raydium"], "context_slot": 477218500},
            },
        ],
        "demo_wallets": [
            {"label": "Consumer Demo Wallet", "address": DEFAULT_DEMO_PAYER, "note": "Demo"},
            {"label": "Retail Demo Wallet", "address": DEFAULT_MERCHANT_WALLET, "note": "Demo"},
        ],
        "attribution": dict(ATTRIBUTION),
    }
    p = tmp_path / "snapshot.json"
    p.write_text(json.dumps(fixture), encoding="utf-8")
    return p


@pytest.fixture()
def client() -> TestClient:
    if SNAPSHOT_PATH.is_file():
        app = create_app(catalog_store=CatalogStore(snapshot_path=SNAPSHOT_PATH), invoice_store=InvoiceStore())
        return TestClient(app)
    with tempfile.TemporaryDirectory() as td:
        snap_path = _build_fixture_snapshot(Path(td))
        app = create_app(catalog_store=CatalogStore(snapshot_path=snap_path), invoice_store=InvoiceStore())
        return TestClient(app)


# --- 1. Pure-Python QR Code SVG Tests ---
def test_qr_versions_1_to_16_bit_exact() -> None:
    for spec in qr_svg._VERSION_SPECS_M:
        _, is_fn = qr_svg._build_base_matrix(spec)
        free_bits = sum(1 for row in is_fn for cell in row if not cell)
        expected = spec.total_codewords * 8 + spec.remainder_bits
        assert free_bits == expected, f"Version {spec.version}: free={free_bits}, expected={expected}"


def test_qr_encode_short_and_long_solana_pay_uri() -> None:
    short_m = qr_svg.encode_qr_matrix("https://pebblepay.app")
    assert len(short_m) == len(short_m[0]) == 25  # Version 2 for 21 bytes
    # Top-left finder pattern 7x7 outer ring checks
    assert all(short_m[0][c] for c in range(7))
    assert all(short_m[6][c] for c in range(7))
    assert short_m[3][3] is True
    assert short_m[1][1] is False

    uri = (
        f"solana:{DEFAULT_MERCHANT_WALLET}?amount=13.52&spl-token={USDC_MINT}"
        f"&reference={DEFAULT_DEMO_PAYER}&label=Caf%C3%A9+Lumi&message=Flat+White&memo=PebblePay:pp_123456"
    )
    svg = qr_svg.render_qr_svg(uri, module_size=5, border=3)
    assert svg.startswith("<svg ")
    assert 'shape-rendering="crispEdges"' in svg
    assert "<path d=" in svg
    assert svg.endswith("</svg>")

    # Verify Version 13-16 support for long merchant Solana Pay URIs (up to 450 bytes)
    long_m = qr_svg.encode_qr_matrix("x" * 350)
    assert len(long_m) == len(long_m[0]) == 73  # Version 14

    with pytest.raises(ValueError):
        qr_svg.encode_qr_matrix("")
    with pytest.raises(ValueError):
        qr_svg.encode_qr_matrix("x" * 500)


# --- 2. Base58 & Solana Wire Serialization Tests ---
def test_base58_and_pubkey_validation() -> None:
    assert is_valid_solana_pubkey(DEFAULT_MERCHANT_WALLET)
    assert is_valid_solana_pubkey(DEFAULT_MERCHANT_USDC_ATA)
    assert is_valid_solana_pubkey(DEFAULT_DEMO_PAYER)
    assert is_valid_solana_pubkey(USDC_MINT)

    raw = b58decode(DEFAULT_MERCHANT_WALLET)
    assert len(raw) == 32
    assert b58encode(raw) == DEFAULT_MERCHANT_WALLET

    ref = derive_reference_pubkey("pebblepay:test:seed")
    assert is_valid_solana_pubkey(ref)
    assert ref == derive_reference_pubkey("pebblepay:test:seed")

    for bad in ("", "not-a-pubkey", "0OIl" * 10, "12345", "a" * 50):
        assert not is_valid_solana_pubkey(bad)


def test_direct_usdc_memo_wire_tx_serialization() -> None:
    recent_bh = derive_reference_pubkey("mock_blockhash")
    tx_b64 = build_unsigned_usdc_memo_tx_b64(
        payer_wallet=DEFAULT_DEMO_PAYER,
        payer_usdc_ata=derive_reference_pubkey("payer_ata"),
        merchant_usdc_ata=DEFAULT_MERCHANT_USDC_ATA,
        usdc_raw_amount=13_540_000,
        memo_text="PebblePay:pp_unit_test",
        recent_blockhash=recent_bh,
    )
    raw = base64.b64decode(tx_b64)
    # 1 signature slot: first byte is 0x01, followed by 64 zero bytes
    assert raw[0] == 1
    assert raw[1:65] == b"\x00" * 64
    assert b"PebblePay:pp_unit_test" in raw


# --- 3. Secret-Safety & Tier Detection Tests ---
def test_api_tier_info_never_leaks_secrets(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:
    fake_secret = "CG-TOPSECRET-DO-NOT-LEAK-99999"
    monkeypatch.setenv("COINGECKO_PRO_API_KEY", fake_secret)
    monkeypatch.delenv("COINGECKO_DEMO_API_KEY", raising=False)

    tier = detect_coingecko_tier()
    assert tier.tier == "pro"
    assert tier.has_key is True
    assert fake_secret not in repr(tier)
    assert fake_secret not in json.dumps(asdict(tier))

    health = client.get("/api/health").json()
    assert health["api_tier"] == "pro"
    assert fake_secret not in json.dumps(health)

    catalog = client.get("/api/catalog").json()
    assert catalog["api_tier"] == "pro"
    assert fake_secret not in json.dumps(catalog)


# --- 4. Health & Catalog Contract Tests ---
def test_health_endpoint_contract(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "PebblePay"
    assert data["version"] == "1.0.0"
    assert data["supported_currencies"] == list(SUPPORTED_CURRENCY_CODES)
    assert len(data["supported_currencies"]) == 9
    assert data["token_count"] >= 7
    assert data["solana_slot"] > 0
    assert data["attribution"] == ATTRIBUTION


def test_catalog_endpoint_contract(client: TestClient) -> None:
    resp = client.get("/api/catalog")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["currencies"]) == 9
    assert len(data["presets"]) >= 1
    assert len(data["demo_wallets"]) == 2
    categories = {t["category"] for t in data["tokens"]}
    assert {"everyday", "rwa", "guardrail_demo"}.issubset(categories)
    rwa_tokens = [t for t in data["tokens"] if t["category"] == "rwa"]
    assert all(t["token_program"] == "token2022" and t["on_chain_verified"] for t in rwa_tokens)
    assert data["attribution"] == ATTRIBUTION


# --- 5. Quote & Guardrail Logic Tests ---
def test_quote_direct_usdc_ready_and_beats_card(client: TestClient) -> None:
    resp = client.post(
        "/api/quote",
        json={"currency": "EUR", "amount": 12.50, "token_mint_or_symbol": "USDC", "live": False},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["fiat"]["currency"] == "EUR"
    assert data["fiat"]["formatted"] == "€12.50"
    assert data["quote"]["swap_mode"] == "direct_usdc"
    assert data["quote"]["extra_cost_pct"] < 0.05
    assert data["quote"]["savings_vs_card_fiat"] > 0
    assert data["guardrail"]["status"] == "READY"
    assert 1 <= len(data["alternatives"]) <= 4
    assert data["alternatives"][0]["is_best_value"] is True
    assert data["attribution"] == ATTRIBUTION


@pytest.mark.parametrize(
    ("currency", "amount", "symbol_prefix"),
    [
        ("USD", 9.50, "$"),
        ("EUR", 12.50, "€"),
        ("GBP", 18.00, "£"),
        ("JPY", 1800, "¥"),
        ("NGN", 25000, "₦"),
        ("PHP", 850, "₱"),
        ("CAD", 16.0, "C$"),
        ("AUD", 19.0, "A$"),
        ("MYR", 45.0, "RM"),
    ],
)
def test_quote_all_nine_fiat_currencies_with_sol(
    client: TestClient, currency: str, amount: float, symbol_prefix: str
) -> None:
    resp = client.post(
        "/api/quote",
        json={"currency": currency, "amount": amount, "token_mint_or_symbol": "SOL", "live": False},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["fiat"]["currency"] == currency
    assert data["fiat"]["formatted"].startswith(symbol_prefix)
    assert data["fiat"]["usd_equivalent"] > 0
    assert data["quote"]["input_amount_human"] > 0
    assert data["guardrail"]["status"] == "READY"
    assert data["quote"]["savings_vs_card_fiat"] > 0


def test_quote_rwa_xstock_token2022_ready(client: TestClient) -> None:
    for sym in ("GLDx", "NVDAx"):
        resp = client.post(
            "/api/quote",
            json={"currency": "EUR", "amount": 12.50, "token_mint_or_symbol": sym, "live": False},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["token"]["category"] == "rwa"
        assert data["token"]["token_program"] == "token2022"
        assert data["guardrail"]["status"] == "READY"
        assert data["quote"]["output_usdc_human"] > 10.0


def test_quote_guardrail_blocks_pixel_thin_pool(client: TestClient) -> None:
    resp = client.post(
        "/api/quote",
        json={"currency": "EUR", "amount": 12.50, "token_mint_or_symbol": "Pixel", "live": False},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["guardrail"]["status"] == "BLOCKED"
    assert data["guardrail"]["recommended_switch_symbol"] == "USDC"
    liq_check = next(c for c in data["guardrail"]["checks"] if c["label"] == "Pool Liquidity Depth")
    assert liq_check["passed"] is False


def test_quote_guardrail_blocks_zoth_drained_trap(client: TestClient) -> None:
    resp = client.post(
        "/api/quote",
        json={"currency": "EUR", "amount": 12.50, "token_mint_or_symbol": "ZOTH", "live": False},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["guardrail"]["status"] == "BLOCKED"
    assert data["quote"]["extra_cost_pct"] > 90.0
    integrity = next(c for c in data["guardrail"]["checks"] if c["label"] == "Pool Integrity Check")
    assert integrity["passed"] is False


def test_quote_guardrail_caution_tier() -> None:
    with tempfile.TemporaryDirectory() as td:
        snap_path = _build_fixture_snapshot(Path(td))
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        snap["tokens"].append(
            {
                "symbol": "MIDCAP",
                "name": "Mid Depth Demo Token",
                "mint": derive_reference_pubkey("midcap_mint"),
                "decimals": 6,
                "category": "everyday",
                "token_program": "spl",
                "coingecko_id": None,
                "price_usd": 1.25,
                "change_24h_pct": 0.0,
                "reserve_usd": 55_000.0,  # Between $25K block and $100K caution floor
                "volume_24h_usd": 40_000.0,
                "on_chain_verified": True,
                "default_verdict_hint": "CAUTION",
                "recorded_quote": {
                    "swap_mode": "ExactOut",
                    "effective_spread_pct": 0.45,
                    "price_impact_pct": 0.20,
                    "output_recovery_ratio": 1.0,
                    "route_labels": ["Raydium"],
                    "context_slot": 477218500,
                },
            }
        )
        custom_path = Path(td) / "caution_snap.json"
        custom_path.write_text(json.dumps(snap), encoding="utf-8")
        c = TestClient(create_app(catalog_store=CatalogStore(snapshot_path=custom_path)))
        resp = c.post(
            "/api/quote",
            json={"currency": "USD", "amount": 20.0, "token_mint_or_symbol": "MIDCAP", "live": False},
        )
        assert resp.status_code == 200
        assert resp.json()["guardrail"]["status"] == "CAUTION"


def test_quote_validation_errors(client: TestClient) -> None:
    # Unsupported currency -> 422
    assert client.post("/api/quote", json={"currency": "XYZ", "amount": 10, "token_mint_or_symbol": "SOL", "live": False}).status_code == 422
    # Amount <= 0 or > 50000 -> 422
    assert client.post("/api/quote", json={"currency": "USD", "amount": 0, "token_mint_or_symbol": "SOL", "live": False}).status_code == 422
    assert client.post("/api/quote", json={"currency": "USD", "amount": 99999, "token_mint_or_symbol": "SOL", "live": False}).status_code == 422
    # Slippage out of bounds -> 422
    assert client.post("/api/quote", json={"currency": "USD", "amount": 10, "token_mint_or_symbol": "SOL", "slippage_bps": 5, "live": False}).status_code == 422
    # Unknown token -> 404
    assert client.post("/api/quote", json={"currency": "USD", "amount": 10, "token_mint_or_symbol": "NONEXISTENT_XYZ", "live": False}).status_code == 404


# --- 6. Invoices & LRU Store Tests ---
def test_invoice_create_fetch_and_qr_svgs(client: TestClient) -> None:
    resp = client.post(
        "/api/invoices",
        json={
            "merchant_name": "Café Lumi",
            "item_label": "2x Flat White",
            "currency": "EUR",
            "amount": 12.50,
            "payment_token": "SOL",
            "live": False,
        },
    )
    assert resp.status_code == 200
    inv = resp.json()
    inv_id = inv["invoice_id"]
    assert inv_id.startswith("pp_")
    assert inv["merchant_wallet"] == DEFAULT_MERCHANT_WALLET
    assert inv["merchant_usdc_ata"] == DEFAULT_MERCHANT_USDC_ATA
    assert is_valid_solana_pubkey(inv["reference_pubkey"])
    assert inv["solana_pay"]["transfer_uri"].startswith(f"solana:{DEFAULT_MERCHANT_WALLET}")
    assert inv["solana_pay"]["transaction_request_url"].endswith(f"/api/solana-pay/{inv_id}")
    assert "<svg " in inv["solana_pay"]["qr_transfer_svg"]
    assert "<svg " in inv["solana_pay"]["qr_tx_request_svg"]
    assert inv["attribution"] == ATTRIBUTION

    fetched = client.get(f"/api/invoices/{inv_id}")
    assert fetched.status_code == 200
    assert fetched.json()["invoice_id"] == inv_id

    assert client.get("/api/invoices/pp_does_not_exist").status_code == 404

    # Invalid merchant wallet rejected with 422
    bad_wallet = client.post(
        "/api/invoices",
        json={
            "merchant_name": "Bad",
            "item_label": "Item",
            "currency": "USD",
            "amount": 5.0,
            "payment_token": "USDC",
            "merchant_wallet": "not_valid_base58_wallet",
            "live": False,
        },
    )
    assert bad_wallet.status_code == 422


def test_invoice_lru_cap_eviction() -> None:
    lru = InvoiceStore(max_items=3)
    lru.put("a", {"id": "a"})
    lru.put("b", {"id": "b"})
    lru.put("c", {"id": "c"})
    assert lru.get("a") == {"id": "a"}  # Promote 'a'
    lru.put("d", {"id": "d"})  # Should evict 'b'
    assert len(lru) == 3
    assert lru.get("b") is None
    assert lru.get("a") is not None
    assert lru.get("d") is not None


# --- 7. Solana Pay Spec & Honest Simulation Tests (Mocked Offline) ---
def test_solana_pay_get_and_post_direct_usdc_mocked(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    inv = client.post(
        "/api/invoices",
        json={
            "merchant_name": "Driftwood NYC",
            "item_label": "Pour Over",
            "currency": "USD",
            "amount": 9.50,
            "payment_token": "USDC",
            "live": False,
        },
    ).json()
    inv_id = inv["invoice_id"]

    g = client.get(f"/api/solana-pay/{inv_id}")
    assert g.status_code == 200
    assert "Driftwood NYC" in g.json()["label"]
    assert g.json()["icon"].endswith("/api/solana-pay/icon.svg")

    assert client.get("/api/solana-pay/pp_missing").status_code == 404
    assert client.post(f"/api/solana-pay/{inv_id}", json={"account": "invalid_key"}).status_code == 422

    # Mock RPC getTokenAccountsByOwner + getLatestBlockhash
    payer_ata = derive_reference_pubkey("mock_payer_usdc_ata")
    bh = derive_reference_pubkey("mock_recent_bh")

    def fake_rpc_post(_client: Any, method: str, _params: Any, rpc_url: str | None = None) -> dict[str, Any]:
        if method == "getTokenAccountsByOwner":
            return {"result": {"value": [{"pubkey": payer_ata, "account": {"data": {"parsed": {"info": {"tokenAmount": {"amount": "50000000"}}}}}}]}}
        if method == "getLatestBlockhash":
            return {"result": {"value": {"blockhash": bh, "lastValidBlockHeight": 455230000}}}
        raise AssertionError(f"Unexpected RPC method: {method}")

    monkeypatch.setattr("pebblepay.solana_pay._rpc_post", fake_rpc_post)

    p = client.post(f"/api/solana-pay/{inv_id}", json={"account": DEFAULT_DEMO_PAYER})
    assert p.status_code == 200
    body = p.json()
    assert body["settlement_mode"] == "direct_usdc_transfer_checked_memo"
    assert body["is_live_jupiter_tx"] is False
    assert body["merchant_usdc_ata"] == DEFAULT_MERCHANT_USDC_ATA
    raw = base64.b64decode(body["transaction"])
    assert len(raw) > 100
    assert body["attribution"] == ATTRIBUTION


def test_solana_pay_post_atomic_jupiter_mocked(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    inv = client.post(
        "/api/invoices",
        json={
            "merchant_name": "Café Lumi",
            "item_label": "Croissant",
            "currency": "EUR",
            "amount": 12.50,
            "payment_token": "SOL",
            "live": False,
        },
    ).json()
    inv_id = inv["invoice_id"]

    captured_swap_body: dict[str, Any] = {}
    fake_tx_b64 = base64.b64encode(b"\x01" + b"\x00" * 64 + b"FAKE_JUP_SWAP_TX_BYTES").decode()

    def fake_jup_quote(**_kwargs: Any) -> tuple[str, dict[str, Any]]:
        return (
            "ExactOut",
            {
                "inputMint": "So11111111111111111111111111111111111111112",
                "outputMint": USDC_MINT,
                "inAmount": "197231497",
                "outAmount": "13520000",
                "priceImpactPct": "0.00018",
            },
        )

    orig_post = httpx.Client.post

    def fake_httpx_post(self: httpx.Client, url: Any, **kwargs: Any) -> httpx.Response:
        if "jup.ag" in str(url):
            captured_swap_body.update(kwargs.get("json") or {})
            return httpx.Response(
                200,
                json={"swapTransaction": fake_tx_b64, "lastValidBlockHeight": 455229999},
                request=httpx.Request("POST", str(url)),
            )
        return orig_post(self, url, **kwargs)

    monkeypatch.setattr("pebblepay.solana_pay.fetch_jupiter_quote_live", fake_jup_quote)
    monkeypatch.setattr(httpx.Client, "post", fake_httpx_post)

    resp = client.post(f"/api/solana-pay/{inv_id}", json={"account": DEFAULT_DEMO_PAYER})
    assert resp.status_code == 200
    body = resp.json()
    assert captured_swap_body["destinationTokenAccount"] == DEFAULT_MERCHANT_USDC_ATA
    assert captured_swap_body["userPublicKey"] == DEFAULT_DEMO_PAYER
    assert body["is_live_jupiter_tx"] is True
    assert body["settlement_mode"] == "atomic_jupiter_exact_out_to_merchant_usdc"
    assert body["transaction"] == fake_tx_b64
    assert body["exact_usdc_out"] == 13.52


def test_simulate_mainnet_pass_and_honest_payer_balance_needed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. SOL invoice -> simulated PASS
    sol_inv = client.post(
        "/api/invoices",
        json={"merchant_name": "Café", "item_label": "Latte", "currency": "EUR", "amount": 12.5, "payment_token": "SOL", "live": False},
    ).json()

    fake_tx = base64.b64encode(b"\x01" + b"\x00" * 64 + b"SIM_PAYLOAD" * 20).decode()
    monkeypatch.setattr(
        "pebblepay.solana_pay.build_solana_pay_tx_response",
        lambda **_kw: {
            "transaction": fake_tx,
            "settlement_mode": "atomic_jupiter_exact_out_to_merchant_usdc",
            "last_valid_block_height": 455230100,
        },
    )
    monkeypatch.setattr(
        "pebblepay.solana_pay._rpc_post",
        lambda *_a, **_kw: {
            "result": {
                "context": {"slot": 477219900},
                "value": {
                    "err": None,
                    "unitsConsumed": 72354,
                    "logs": [f"Program {JUPITER_V6_PROGRAM_ID} invoke [1]", f"Program {JUPITER_V6_PROGRAM_ID} success"],
                },
            }
        },
    )

    r_pass = client.post(f"/api/invoices/{sol_inv['invoice_id']}/simulate", json={})
    assert r_pass.status_code == 200
    d_pass = r_pass.json()
    assert d_pass["simulation_status"] == "mainnet_atomic_usdc_sim_pass"
    assert d_pass["err"] is None
    assert d_pass["units_consumed"] == 72354
    assert d_pass["jupiter_program_invoked"] is True
    assert d_pass["slot"] == 477219900

    # 2. GLDx invoice -> honest payer balance needed (NEVER fabricate err: None!)
    gldx_inv = client.post(
        "/api/invoices",
        json={"merchant_name": "Café", "item_label": "Latte", "currency": "EUR", "amount": 12.5, "payment_token": "GLDx", "live": False},
    ).json()
    monkeypatch.setattr(
        "pebblepay.solana_pay._rpc_post",
        lambda *_a, **_kw: {
            "result": {
                "context": {"slot": 477219905},
                "value": {
                    "err": {"InstructionError": [1, {"Custom": 6025}]},
                    "unitsConsumed": 1157,
                    "logs": ["Program log: Error: Insufficient token account balance"],
                },
            }
        },
    )
    r_need = client.post(f"/api/invoices/{gldx_inv['invoice_id']}/simulate", json={})
    assert r_need.status_code == 200
    d_need = r_need.json()
    assert d_need["simulation_status"] == "unsigned_swap_built_payer_balance_needed"
    assert d_need["err"] == {"InstructionError": [1, {"Custom": 6025}]}
    assert d_need["swap_tx_bytes"] > 0

    # 3. Guardrail-blocked ZOTH invoice -> blocked before broadcast
    zoth_inv = client.post(
        "/api/invoices",
        json={"merchant_name": "Café", "item_label": "Latte", "currency": "EUR", "amount": 12.5, "payment_token": "ZOTH", "live": False},
    ).json()
    r_blk = client.post(f"/api/invoices/{zoth_inv['invoice_id']}/simulate", json={})
    assert r_blk.status_code == 200
    assert r_blk.json()["simulation_status"] == "blocked_by_guardrail"


# --- 8. Wallet Pay-Options Inspector Tests ---
def test_wallet_pay_options_spl_and_token2022_mocked(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_rpc_post(_c: Any, method: str, params: list[Any], rpc_url: str | None = None) -> dict[str, Any]:
        if method == "getBalance":
            return {"result": {"value": 5_000_000_000}}  # 5.0 SOL
        if method == "getTokenAccountsByOwner":
            prog = params[1].get("programId")
            if prog == SPL_TOKEN_PROGRAM:
                return {
                    "result": {
                        "value": [
                            {"account": {"data": {"parsed": {"info": {"mint": USDC_MINT, "tokenAmount": {"uiAmount": 250.0}}}}}},
                            {"account": {"data": {"parsed": {"info": {"mint": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", "tokenAmount": {"uiAmount": 500.0}}}}}},
                        ]
                    }
                }
            if prog == TOKEN_2022_PROGRAM:
                return {
                    "result": {
                        "value": [
                            {"account": {"data": {"parsed": {"info": {"mint": "Xsv9hRk1z5ystj9MhnA7Lq4vjSsLwzL2nxrwmwtD3re", "tokenAmount": {"uiAmount": 0.5}}}}}},
                        ]
                    }
                }
        raise AssertionError(f"Unexpected RPC call: {method}")

    monkeypatch.setattr("pebblepay.solana_pay._rpc_post", fake_rpc_post)
    resp = client.get(f"/api/wallet/{DEFAULT_DEMO_PAYER}/pay-options?currency=EUR&amount=12.5")
    assert resp.status_code == 200
    body = resp.json()
    assert body["sol_balance"] == 5.0
    assert body["total_matched_tokens"] == 4
    syms = {o["symbol"] for o in body["can_pay_options"]}
    assert syms == {"USDC", "SOL", "JUP", "GLDx"}
    best = [o for o in body["can_pay_options"] if o["is_best_value"]]
    assert len(best) == 1 and best[0]["symbol"] == "USDC"
    assert body["attribution"] == ATTRIBUTION

    assert client.get("/api/wallet/bad_wallet_addr/pay-options?currency=EUR&amount=12.5").status_code == 422


def test_wallet_pay_options_rpc_failure_transparent(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: Any, **_kw: Any) -> None:
        raise httpx.ConnectError("simulated offline RPC")

    monkeypatch.setattr("pebblepay.solana_pay._rpc_post", boom)
    resp = client.get(f"/api/wallet/{DEFAULT_DEMO_PAYER}/pay-options?currency=USD&amount=10")
    assert resp.status_code == 200
    body = resp.json()
    assert body["rpc_live"] is False
    assert body["can_pay_options"] == []
    assert body["total_matched_tokens"] == 0


# --- 9. Benchmark & Evidence Security Tests ---
def test_evidence_path_traversal_and_allowed_files(client: TestClient) -> None:
    # Disallowed extensions and path traversal blocked with 400 or 404
    assert client.get("/api/evidence/secret.env").status_code == 400
    assert client.get("/api/evidence/..%2F..%2F.env").status_code in (400, 404)
    assert client.get("/api/evidence/..secret.json").status_code == 400
    assert client.get("/api/evidence/foo..bar.png").status_code == 400
    # Missing valid extension -> 404
    assert client.get("/api/evidence/does-not-exist-12345.png").status_code == 404

    # Generated live benchmark & evidence files serve cleanly with attribution
    bench = client.get("/api/benchmark")
    assert bench.status_code == 200
    bdata = bench.json()
    assert bdata["attribution"] == ATTRIBUTION
    assert bdata["summary"]["total_verified_tokens"] == 17
    assert client.get("/api/evidence/pebblepay-benchmark.csv").status_code == 200
    assert client.get("/api/evidence/consumer_checkout_cost_and_guardrails.png").status_code == 200
    assert client.get("/api/evidence/multifiat_solana_pay_comparison.png").status_code == 200


def test_attribution_present_on_core_endpoints(client: TestClient) -> None:
    for resp in (
        client.get("/api/health"),
        client.get("/api/catalog"),
        client.post("/api/quote", json={"currency": "EUR", "amount": 12.5, "token_mint_or_symbol": "USDC", "live": False}),
    ):
        assert resp.status_code == 200
        attr = resp.json()["attribution"]
        assert attr["coingecko_text"] == "Data provided by CoinGecko"
        assert attr["coingecko_url"] == "https://www.coingecko.com/en/api"
        assert attr["geckoterminal_text"] == "On-chain data provided by GeckoTerminal"
        assert attr["geckoterminal_url"] == "https://www.geckoterminal.com"
