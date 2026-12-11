"""PebblePay FastAPI backend — Multi-Fiat Solana Pay, Jupiter ExactOut, Guardrails & Evidence Server."""

from __future__ import annotations

import json
import os
import secrets
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from pebblepay import ATTRIBUTION, __version__
from pebblepay.checkout_router import compute_checkout_quote
from pebblepay.pricing_engine import (
    BENCHMARK_JSON_PATH,
    CatalogStore,
    DEFAULT_DEMO_PAYER,
    DEFAULT_MERCHANT_USDC_ATA,
    DEFAULT_MERCHANT_WALLET,
    EVIDENCE_DIR,
    REPO_ROOT,
    SUPPORTED_CURRENCY_CODES,
    detect_coingecko_tier,
)
from pebblepay.solana_pay import (
    build_solana_pay_artifacts,
    build_solana_pay_tx_response,
    derive_reference_pubkey,
    inspect_wallet_pay_options,
    is_valid_solana_pubkey,
    resolve_usdc_token_account,
    simulate_invoice_settlement,
)

WEB_DIR = REPO_ROOT / "web"
INVOICE_LRU_MAX = 200
ALLOWED_EVIDENCE_EXTS = {".png", ".json", ".csv"}

_PEBBLE_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="16" fill="#0F766E"/>'
    '<circle cx="28" cy="34" r="14" fill="#F8FAFC"/>'
    '<circle cx="42" cy="24" r="8" fill="#5EEAD4"/>'
    "</svg>"
)


class QuoteRequest(BaseModel):
    currency: str = Field(..., min_length=3, max_length=6)
    amount: float = Field(..., gt=0, le=50_000)
    token_mint_or_symbol: str = Field(..., min_length=1, max_length=64)
    slippage_bps: int = Field(default=50, ge=10, le=500)
    live: bool = True


class InvoiceCreateRequest(BaseModel):
    merchant_name: str = Field(..., min_length=1, max_length=120)
    item_label: str = Field(..., min_length=1, max_length=160)
    currency: str = Field(..., min_length=3, max_length=6)
    amount: float = Field(..., gt=0, le=50_000)
    payment_token: str = Field(..., min_length=1, max_length=64)
    merchant_wallet: str | None = Field(default=None, max_length=64)
    slippage_bps: int = Field(default=50, ge=10, le=500)
    live: bool = True


class SolanaPayPostRequest(BaseModel):
    account: str = Field(..., min_length=32, max_length=48)


class SimulateRequest(BaseModel):
    payer_account: str | None = Field(default=None, max_length=48)


class InvoiceStore:
    """Bounded LRU in-memory store for PebblePay invoices."""

    def __init__(self, max_items: int = INVOICE_LRU_MAX) -> None:
        self.max_items = max_items
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def put(self, invoice_id: str, payload: dict[str, Any]) -> None:
        if invoice_id in self._items:
            self._items.move_to_end(invoice_id)
        self._items[invoice_id] = payload
        while len(self._items) > self.max_items:
            self._items.popitem(last=False)

    def get(self, invoice_id: str) -> dict[str, Any] | None:
        item = self._items.get(invoice_id)
        if item is not None:
            self._items.move_to_end(invoice_id)
        return item

    def __len__(self) -> int:
        return len(self._items)


def _safe_web_file(filename: str, media_type: str) -> FileResponse:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid asset path.")
    base = WEB_DIR.resolve()
    target = (base / filename).resolve()
    if not target.is_relative_to(base):
        raise HTTPException(status_code=400, detail="Path outside web root.")
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Frontend asset '{filename}' not found.")
    return FileResponse(path=str(target), media_type=media_type)


def create_app(
    *,
    catalog_store: CatalogStore | None = None,
    invoice_store: InvoiceStore | None = None,
) -> FastAPI:
    app = FastAPI(
        title="PebblePay API",
        version=__version__,
        description="Everyday Multi-Fiat Solana Pay & Jupiter ExactOut Consumer Checkout with CoinGecko & GeckoTerminal Guardrails.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    store = catalog_store or CatalogStore()
    invoices = invoice_store or InvoiceStore()
    app.state.catalog_store = store
    app.state.invoice_store = invoices

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return _safe_web_file("index.html", "text/html; charset=utf-8")

    @app.get("/styles.css", include_in_schema=False)
    def serve_styles() -> FileResponse:
        return _safe_web_file("styles.css", "text/css; charset=utf-8")

    @app.get("/app.js", include_in_schema=False)
    def serve_app_js() -> FileResponse:
        return _safe_web_file("app.js", "application/javascript; charset=utf-8")

    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        snap = store.load()
        tier = detect_coingecko_tier()
        return {
            "status": "ok",
            "service": "PebblePay",
            "version": __version__,
            "api_tier": tier.tier,
            "solana_slot": snap["solana_slot"],
            "supported_currencies": list(SUPPORTED_CURRENCY_CODES),
            "token_count": len(snap["tokens"]),
            "attribution": dict(ATTRIBUTION),
        }

    @app.get("/api/catalog")
    def api_catalog() -> dict[str, Any]:
        return store.public_catalog_payload()

    @app.post("/api/quote")
    def api_quote(body: QuoteRequest) -> dict[str, Any]:
        try:
            return compute_checkout_quote(
                store,
                currency=body.currency,
                amount=body.amount,
                token_mint_or_symbol=body.token_mint_or_symbol,
                slippage_bps=body.slippage_bps,
                live=body.live,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/invoices")
    def api_create_invoice(body: InvoiceCreateRequest, request: Request) -> dict[str, Any]:
        merchant_wallet = (body.merchant_wallet or DEFAULT_MERCHANT_WALLET).strip()
        if not is_valid_solana_pubkey(merchant_wallet):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid Solana merchant_wallet public key: {merchant_wallet}",
            )

        try:
            quote_summary = compute_checkout_quote(
                store,
                currency=body.currency,
                amount=body.amount,
                token_mint_or_symbol=body.payment_token,
                slippage_bps=body.slippage_bps,
                live=body.live,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        if merchant_wallet == DEFAULT_MERCHANT_WALLET:
            merchant_usdc_ata = DEFAULT_MERCHANT_USDC_ATA
        else:
            resolved_ata = resolve_usdc_token_account(merchant_wallet)
            merchant_usdc_ata = resolved_ata or DEFAULT_MERCHANT_USDC_ATA

        invoice_id = f"pp_{secrets.token_hex(6)}"
        created_at = (
            datetime.now(timezone.utc)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        reference_pubkey = derive_reference_pubkey(
            f"pebblepay:ref:{invoice_id}:{merchant_wallet}:{created_at}"
        )
        base_url = str(request.base_url).rstrip("/")

        solana_pay_artifacts = build_solana_pay_artifacts(
            invoice_id=invoice_id,
            merchant_wallet=merchant_wallet,
            merchant_name=body.merchant_name.strip(),
            item_label=body.item_label.strip(),
            usdc_amount=float(quote_summary["fiat"]["usdc_settlement_amount"]),
            reference_pubkey=reference_pubkey,
            payment_symbol=str(quote_summary["token"]["symbol"]),
            base_url=base_url,
        )

        record: dict[str, Any] = {
            "invoice_id": invoice_id,
            "created_at_utc": created_at,
            "merchant_name": body.merchant_name.strip(),
            "item_label": body.item_label.strip(),
            "merchant_wallet": merchant_wallet,
            "merchant_usdc_ata": merchant_usdc_ata,
            "reference_pubkey": reference_pubkey,
            "slippage_bps": body.slippage_bps,
            "quote_summary": quote_summary,
            "solana_pay": solana_pay_artifacts,
            "attribution": dict(ATTRIBUTION),
        }
        invoices.put(invoice_id, record)
        return record

    @app.get("/api/invoices/{invoice_id}")
    def api_get_invoice(invoice_id: str) -> dict[str, Any]:
        record = invoices.get(invoice_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Invoice '{invoice_id}' not found.")
        return record

    @app.get("/api/solana-pay/icon.svg", include_in_schema=False)
    def api_solana_pay_icon() -> Response:
        return Response(content=_PEBBLE_ICON_SVG, media_type="image/svg+xml")

    @app.get("/api/solana-pay/{invoice_id}")
    def api_solana_pay_get(invoice_id: str, request: Request) -> dict[str, Any]:
        record = invoices.get(invoice_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Invoice '{invoice_id}' not found.")
        base_url = str(request.base_url).rstrip("/")
        return {
            "label": f"{record['merchant_name']} (PebblePay)",
            "icon": f"{base_url}/api/solana-pay/icon.svg",
            "attribution": dict(ATTRIBUTION),
        }

    @app.post("/api/solana-pay/{invoice_id}")
    def api_solana_pay_post(invoice_id: str, body: SolanaPayPostRequest) -> dict[str, Any]:
        record = invoices.get(invoice_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Invoice '{invoice_id}' not found.")
        if not is_valid_solana_pubkey(body.account):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid Solana account public key: {body.account}",
            )
        try:
            return build_solana_pay_tx_response(
                invoice=record,
                payer_account=body.account,
                store=store,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/invoices/{invoice_id}/simulate")
    def api_simulate_invoice(
        invoice_id: str, body: SimulateRequest | None = None
    ) -> dict[str, Any]:
        record = invoices.get(invoice_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Invoice '{invoice_id}' not found.")
        payer = (body.payer_account if body and body.payer_account else DEFAULT_DEMO_PAYER).strip()
        if not is_valid_solana_pubkey(payer):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid Solana payer_account public key: {payer}",
            )
        try:
            return simulate_invoice_settlement(
                invoice=record,
                store=store,
                payer_account=payer,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/wallet/{wallet_address}/pay-options")
    def api_wallet_pay_options(
        wallet_address: str,
        currency: str = Query(default="EUR", min_length=3, max_length=6),
        amount: float = Query(default=12.50, gt=0, le=50_000),
    ) -> dict[str, Any]:
        if not is_valid_solana_pubkey(wallet_address):
            raise HTTPException(
                status_code=422,
                detail=f"Invalid Solana wallet_address public key: {wallet_address}",
            )
        try:
            return inspect_wallet_pay_options(
                wallet_address=wallet_address,
                currency=currency,
                amount=amount,
                store=store,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/benchmark")
    def api_benchmark() -> JSONResponse:
        if not BENCHMARK_JSON_PATH.is_file():
            raise HTTPException(
                status_code=404,
                detail="Benchmark evidence not generated yet. Run benchmarks/run_checkout_benchmark.py first.",
            )
        payload = json.loads(BENCHMARK_JSON_PATH.read_text(encoding="utf-8"))
        payload["attribution"] = dict(ATTRIBUTION)
        return JSONResponse(content=payload)

    @app.get("/api/evidence/{filename}")
    def api_evidence_file(filename: str) -> FileResponse:
        if "/" in filename or "\\" in filename or ".." in filename or filename.startswith("."):
            raise HTTPException(status_code=400, detail="Invalid evidence filename.")
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_EVIDENCE_EXTS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported evidence extension '{ext}'. Allowed: .png, .json, .csv.",
            )
        base = EVIDENCE_DIR.resolve()
        target = (base / filename).resolve()
        if not target.is_relative_to(base):
            raise HTTPException(status_code=400, detail="Path traversal blocked.")
        if not target.is_file():
            raise HTTPException(status_code=404, detail=f"Evidence file '{filename}' not found.")

        media_map = {
            ".png": "image/png",
            ".json": "application/json",
            ".csv": "text/csv; charset=utf-8",
        }
        return FileResponse(path=str(target), media_type=media_map[ext])

    return app


app = create_app()


def main() -> None:
    host = os.getenv("PEBBLEPAY_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("PEBBLEPAY_PORT", "8088").strip() or "8088")
    uvicorn.run("pebblepay.api:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
