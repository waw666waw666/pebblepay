# PebblePay — Technical Architecture & Protocol Specification

> **[Data provided by CoinGecko](https://www.coingecko.com/en/api)** | **[On-chain data provided by GeckoTerminal](https://www.geckoterminal.com)** | **License:** [MIT](../LICENSE)
>
> **Design Principle (Consumer Apps Track Lens):** *"Could someone new to crypto use it without help?"* — *"If they mainly use it to do something, enter Consumer."* All multi-source FX math, liquidity risk scoring, wire-format transaction construction, and Mainnet RPC verification happen inside deterministic Python modules so the consumer sees only plain-English pricing, a Green/Amber/Red guardrail verdict, a scannable Solana Pay QR code, and an honest preflight proof.

---

## 1. End-to-End System Architecture

```mermaid
flowchart TD
    UI["Consumer Checkout and Merchant POS UI (web/)"]
    API["FastAPI Application Server (src/pebblepay/api.py)"]

    PE["Pricing and Mint Engine (src/pebblepay/pricing_engine.py)"]
    CR["Checkout Router and Guardrails (src/pebblepay/checkout_router.py)"]
    SP["Solana Pay and RPC Simulator (src/pebblepay/solana_pay.py)"]
    QR["Pure-Python ISO QR SVG Encoder (src/pebblepay/qr_svg.py)"]
    SNAP["Recorded Live Mainnet Snapshot (data/live_consumer_snapshot.json)"]
    LRU["Bounded Invoice LRU Store (max 200 invoices)"]

    CG["CoinGecko v3 API (/simple/price, 9 currencies, 3-tier adapter)"]
    GT["GeckoTerminal v2 API (/networks/solana/tokens/multi)"]
    JUPQ["Jupiter Lite v1 Quote API (ExactOut and ExactIn_fallback)"]
    JUPS["Jupiter Lite v1 Swap API (POST /swap/v1/swap)"]
    RPC["Solana Mainnet RPC (getMultipleAccounts, getBalance, simulateTransaction)"]
    WALLET["Customer Solana Wallet (Phantom, Solflare, Backpack)"]

    UI -->|"GET /api/catalog, POST /api/quote"| API
    UI -->|"POST /api/invoices, POST /simulate"| API
    UI -->|"GET /api/wallet/{addr}/pay-options"| API

    API --> PE
    API --> CR
    API --> SP
    API --> LRU

    PE -->|"1 batched FX + spot call"| CG
    PE -->|"1 batched 17-mint liquidity call"| GT
    PE -->|"Batched mint verification"| RPC
    PE <-->|"TTL cache + transparent fallback"| SNAP

    CR -->|"Reads verified catalog + FX"| PE
    CR -->|"ExactOut / ExactIn quotes (20s TTL)"| JUPQ

    SP -->|"Renders V1-V16 ECC-M SVG QRs"| QR
    SP -->|"Atomic swap to merchant_usdc_ata"| JUPS
    SP -->|"SPL + Token-2022 balances and dry-run sim"| RPC

    WALLET -->|"Scans Solana Pay QR to GET/POST /api/solana-pay/{id}"| API
    API -->|"Returns real unsigned base64 transaction"| WALLET
```

---

## 2. Checkout, Transaction Request & Dry-Run Settlement Sequence

```mermaid
sequenceDiagram
    actor Customer
    participant UI as PebblePay Web UI
    participant API as FastAPI Backend
    participant CG as CoinGecko and GeckoTerminal
    participant JUP as Jupiter Lite v1
    participant RPC as Solana Mainnet RPC
    participant Wallet as Customer Solana Wallet

    Note over API,CG: Catalog bootstrapped with 1 CoinGecko FX call, 1 GeckoTerminal multi-mint call, and 1 RPC getMultipleAccounts batch
    Customer->>UI: Selects bill (e.g. Cafe Lumi EUR 12.50) and token (e.g. SOL, GLDx, or ZOTH)
    UI->>API: POST /api/quote (currency, amount, token, slippage_bps=50)
    API->>API: Converts local fiat via CoinGecko FX to exact target_usdc_raw (13,530,540)
    API->>JUP: GET /swap/v1/quote (ExactOut to USDC, fallback calibrated ExactIn)
    JUP-->>API: inAmount, outAmount, swapUsdValue, priceImpactPct, routePlan
    API->>API: Evaluates 5-check 3-tier Consumer Guardrail (READY / CAUTION / BLOCKED)
    API-->>UI: Quote + plain-English verdict + card savings + top-4 cheapest alternatives

    UI->>API: POST /api/invoices (creates invoice pp_id + reference_pubkey)
    API-->>UI: Solana Pay Transfer URI + Transaction Request URL + pure-Python SVG QRs

    alt Guardrail Status is BLOCKED (e.g. Pixel or ZOTH)
        UI-->>Customer: Blocks checkout, veils QR code, recommends 1-click switch to USDC
        Customer->>UI: Clicks Verify on Solana Mainnet (Dry-Run)
        UI->>API: POST /api/invoices/{id}/simulate
        API-->>UI: blocked_by_guardrail (0 CU, 0 bytes, zero RPC broadcast)
    else Guardrail Status is READY or CAUTION
        Customer->>UI: Clicks Verify on Solana Mainnet (Dry-Run)
        UI->>API: POST /api/invoices/{id}/simulate
        alt Paying Direct USDC
            API->>RPC: getTokenAccountsByOwner + getLatestBlockhash
            API->>API: Compiles unsigned Legacy tx (SPL TransferChecked + SPL Memo v2)
        else Paying Non-USDC (SOL, JUP, BONK, WIF, RAY, GLDx, etc.)
            API->>JUP: POST /swap/v1/swap (destinationTokenAccount = merchant_usdc_ata)
            JUP-->>API: Real unsigned Jupiter v6 swapTransaction (base64)
        end
        API->>RPC: simulateTransaction (sigVerify=false, replaceRecentBlockhash=true)
        RPC-->>API: slot, err, unitsConsumed, logs (Zero real funds moved)
        API-->>UI: Honest status (sim_pass OR unsigned_swap_built_payer_balance_needed)
    end

    opt Real Customer Payment via Solana Pay Wallet
        Wallet->>API: GET /api/solana-pay/{id} (fetches merchant label and icon)
        Wallet->>API: POST /api/solana-pay/{id} with payer account pubkey
        API-->>Wallet: Unsigned base64 transaction settling exact USDC to merchant_usdc_ata
        Wallet->>RPC: Customer reviews, signs locally, and broadcasts on Solana Mainnet
    end
```

---

## 3. Data Pipeline & Multi-Fiat Pricing Mathematics

All formulas below match the exact implementation in [src/pebblepay/pricing_engine.py](../src/pebblepay/pricing_engine.py) and [src/pebblepay/checkout_router.py](../src/pebblepay/checkout_router.py).

### 3.1 CoinGecko Multi-Fiat FX Anchor & Micro-USDC Settlement Conversion

`fetch_coingecko_fx_and_prices()` executes a single `GET /simple/price` call across all CoinGecko-listed catalog IDs and all 9 currencies (`USD`, `EUR`, `GBP`, `CAD`, `AUD`, `JPY`, `MYR`, `NGN`, `PHP`) with `include_24hr_change=true`.

To guarantee fiat-to-USDC parity even when `USDC` trades slightly off `$1.0000` (e.g., `$0.999254` at Slot `#477,223,741`), FX rates are anchored to CoinGecko's `usd-coin` entry:

```text
For USD:
    units_per_usd = 1.0
    usd_per_unit  = 1.0

For each non-USD currency c in {EUR, GBP, CAD, AUD, JPY, MYR, NGN, PHP}:
    units_per_usd(c) = coingecko["usd-coin"][c] / max(coingecko["usd-coin"]["usd"], 1e-9)
    usd_per_unit(c)  = 1.0 / units_per_usd(c)
```

For any merchant bill of local amount `A` in currency `c`:

```text
usd_equivalent        = A * usd_per_unit(c)
usdc_settlement_raw   = max(1_000, round((usd_equivalent / max(usdc_usd, 0.95)) * 1_000_000))
usdc_settlement_exact = usdc_settlement_raw / 1_000_000.0
network_fee_usd       = (5_000 / 1e9) * max(sol_usd, 1.0)
traditional_card_usd  = usd_equivalent * 0.029 + 0.30
```

At live capture (`1 EUR = $1.0816357`, `usdc_usd = $0.999254`, `sol_usd = $68.75`), `Café Lumi €12.50` resolves deterministically to `$13.5204 USD`, `13,530,540` raw micro-USDC (`13.53054 USDC`), a `$0.000344` Solana base fee, and a `$0.6921` (`€0.6399` / `5.12%`) traditional card benchmark.

### 3.2 Batched GeckoTerminal Liquidity & Canonical Spam-Pool Protection

- `fetch_geckoterminal_tokens_multi()` fetches all 17 mints in **one HTTP request** via `GET https://api.geckoterminal.com/api/v2/networks/solana/tokens/multi/{comma_separated_mints}` (maximum 30 mints per batch), avoiding burst HTTP `429` throttling.
- During live Mainnet recon, `?include=top_pools` on canonical major tokens (`WSOL`, `USDC`) occasionally returned spoofed/manipulated pools. Production code therefore uses CoinGecko `/simple/price` as the canonical USD spot & FX price when available (`price_usd = cg_price if cg_price > 0 else gt_price`) while extracting GeckoTerminal's token-level `total_reserve_in_usd` and `volume_usd.h24` strictly for consumer liquidity guardrails and long-tail/RWA pricing.
- All 17 mints must pass live Solana Mainnet RPC `getMultipleAccounts` (`jsonParsed`, `isInitialized == true`, valid `decimals`, owner in `{SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}`) and carry a live GeckoTerminal entry (`price_usd > 0`), or they are dropped before entering `CatalogStore`.
- `CatalogStore` caches the snapshot in memory (`ttl_seconds = 180` default) and transparently falls back to the recorded live Mainnet snapshot (`data/live_consumer_snapshot.json`) when offline or rate-limited.

### 3.3 Drift-Free Live Jupiter Spread & Drained-Pool Value-Loss Accounting

`fetch_jupiter_quote_live()` caches responses for `20.0s` (keyed by `(input_mint, target_usdc_raw, slippage_bps)`) so sequential `/api/quote` and `/api/invoices` calls avoid duplicate upstream requests.

1. **Primary (`ExactOut`):** Locks exact `outputMint = USDC_MINT` and `amount = target_usdc_raw`, returning exact `inAmount` and worst-case `otherAmountThreshold`.
2. **Fallback (`ExactIn_fallback`):** Used automatically for Token-2022 xStock RWAs (`GLDx`, `TSLAx`, `NVDAx`, `SPCXx`, `BRK.Bx`) and thin AMMs lacking `ExactOut` support. Estimates `est_in_raw = round((target_usd / input_price_usd) * 10^decimals)`. If the initial `ExactIn` quote delivers `>= 50%` of target but less than `100%`, PebblePay runs a single calibration pass `adj_in_raw = ceil(est_in_raw * (target_usdc_raw / out_raw) * 1.0005)` so the merchant receives at least exact USDC.
3. **Drift-Free Cost Calculation:** Comparing a live Jupiter `inAmount` against an older CoinGecko snapshot spot price creates artificial spread noise during volatile markets. PebblePay prefers Jupiter's live `swapUsdValue` whenever returned and `> 0`:

```text
input_value_usd  = live_swap_usd if (live_swap_usd is not None and live_swap_usd > 0)
                   else input_amount_human * token_price_usd
output_value_usd = output_usdc_human * usdc_usd
jup_impact_pct   = abs(float(priceImpactPct)) * 100.0

Case A — Collapsed / Drained Pool (output_usdc_human < 0.90 * usdc_settlement_exact):
    ref_in_usd       = max(input_value_usd, usd_equivalent)
    loss_usd         = max(0.0, ref_in_usd - output_value_usd)
    loss_pct         = (loss_usd / max(ref_in_usd, 1e-9)) * 100.0
    price_impact_pct = max(jup_impact_pct, loss_pct)
    extra_cost_usd   = loss_usd + network_fee_usd

Case B — Normal Delivery (output_usdc_human >= 0.90 * usdc_settlement_exact):
    spread_usd       = max(0.0, input_value_usd - output_value_usd)
    impact_floor_usd = (jup_impact_pct / 100.0) * usd_equivalent
    price_impact_pct = jup_impact_pct
    extra_cost_usd   = max(spread_usd, impact_floor_usd) + network_fee_usd

extra_cost_fiat      = extra_cost_usd / usd_per_unit(c)
extra_cost_pct       = (extra_cost_usd / max(usd_equivalent, 1e-9)) * 100.0
savings_vs_card_fiat = traditional_card_fee_fiat - extra_cost_fiat
```

This guarantees that drained traps like `ZOTH` (`$0.0083` pool returning `$0.008565 USDC` on a `$13.52` bill) honestly surface `99.9392%` value loss (`$13.5122` lost) even if an upstream AMM reports a distorted raw price impact field.

---

## 4. Five-Check, Three-Tier Consumer Safety Guardrail

Implemented in `_evaluate_guardrail()` ([src/pebblepay/checkout_router.py](../src/pebblepay/checkout_router.py)). Any single `BLOCKED` trigger overrides all other checks and halts checkout; if zero `BLOCKED` triggers fire and one or more `CAUTION` triggers fire, status is `CAUTION`; otherwise status is `READY`.

| # | Check Name | Scope | `READY` (Pass) | `CAUTION` (Amber) | `BLOCKED` (Red) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **On-Chain Mint Verified** | All tokens | Verified via Mainnet `getMultipleAccounts` (`SPL` or `Token-2022`, initialized, valid decimals) | — | Not verified on Solana Mainnet |
| **2** | **Pool Liquidity Depth** | Non-USDC (direct USDC auto-passes) | `reserve_usd >= $100,000` | `$25,000 <= reserve_usd < $100,000` | `reserve_usd < $25,000` (catches `Pixel` at `$1,544.52`) |
| **3** | **Bill vs Pool Size** | Non-USDC | `order_share_pct <= 0.50%` | `0.50% < order_share_pct <= 2.00%` | `order_share_pct > 2.00%` |
| **4** | **Pool Integrity Check** | Non-USDC | Normal volume-to-reserve ratio | — | `reserve_usd < $1,000` AND `volume_24h_usd > $50,000` (catches drained wash-trade pool `ZOTH`: `$0.0083` reserve vs `$11.99M` 24h volume) |
| **5** | **Swap Cost & Execution** | All tokens | Active route, `output_usdc >= 95%` of bill, `price_impact < 0.75%`, `extra_cost < 0.75%` | `0.75% <= impact < 3.00%` OR `0.75% <= extra_cost < 3.00%` | `swap_mode == "no_route"`, OR `output_usdc < 95%` of required merchant USDC (`< 90%` triggers collapsed-pool loss accounting), OR `impact >= 3.00%`, OR `extra_cost >= 3.00%` |

Every guardrail verdict returns plain-English `badge_label`, `headline`, `explanation`, `recommended_switch_symbol` (`USDC`), `savings_by_switching_fiat`, and the full structured `checks` array displayed inside the progressive-disclosure drawer.

---

## 5. Pure-Python ISO/IEC 18004 QR Code Encoder (`src/pebblepay/qr_svg.py`)

PebblePay ships a zero-dependency, standards-compliant QR encoder so Solana Pay invoices work fully offline without external QR libraries or remote image CDNs:

- **Specification:** ISO/IEC 18004 Byte Mode (`0100`), Error Correction Level M (`00`, ~15% recovery), **Versions 1 through 16** (`21x21` up to `81x81` modules).
- **Capacity:** Up to **`450` UTF-8 bytes** at Version 16-M (`7` Group-1 blocks of `45` data bytes + `3` Group-2 blocks of `46` data bytes = `453` data codewords, `28` ECC codewords per block, `733` total codewords, `3` remainder bits; `453 * 8 - (4 + 16) = 3,604` payload bits = `450` bytes), comfortably accommodating full Solana Pay Transfer URIs with recipient, mint, reference pubkey, merchant label, item note, and memo.
- **Error Correction:** Reed-Solomon polynomial division over `GF(256)` using primitive polynomial `0x11D` (`x^8 + x^4 + x^3 + x^2 + 1`), with ISO block interleaving across Group 1 and Group 2 codewords and ECC blocks.
- **Format & Version Info:** Exact BCH(15,5) format bits (generator `0x537`, XOR mask `0x5412`) placed in both redundant locations, plus BCH(18,6) version bits (generator `0x1F25`) for Versions 7–16.
- **Mask Optimization:** Evaluates all 8 ISO mask functions (`0`–`7`) using all four ISO penalty rules (`N1` adjacent runs >= 5, `N2` 2x2 same-color blocks, `N3` 1:1:3:1:1 finder-like patterns, `N4` dark/light balance) and selects the minimum-penalty matrix.
- **Vector Rendering:** Horizontal run-length encoding into a single `<path>` element with `shape-rendering="crispEdges"` and `role="img"`. Verified bit-exact across all 16 versions in `tests/test_pebblepay.py::test_qr_versions_1_to_16_bit_exact`.

---

## 6. Solana Pay Protocol, Transaction Builders & Simulation Taxonomy

Implemented in [src/pebblepay/solana_pay.py](../src/pebblepay/solana_pay.py) and exposed via [src/pebblepay/api.py](../src/pebblepay/api.py).

### 6.1 Dual Solana Pay Modes
Every invoice (`POST /api/invoices`) generates both artifacts and renders both inline SVG QR codes:

1. **Solana Pay Transfer Request URI (Direct USDC):**
   ```text
   solana:<merchant_wallet>?amount=<usdc>&spl-token=EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v&reference=<base58_ref>&label=<merchant>&message=<item>&memo=PebblePay:<invoice_id>
   ```
   Where `reference` is a deterministic 32-byte Base58 pubkey derived via `SHA-256("pebblepay:ref:<invoice_id>:<merchant_wallet>:<created_at>")`.
2. **Solana Pay Transaction Request Protocol (Pay With Any Token -> Exact Merchant USDC):**
   - QR encodes `solana:<base_url>/api/solana-pay/<invoice_id>`.
   - `GET /api/solana-pay/{invoice_id}` returns `{"label": "<merchant> (PebblePay)", "icon": "<base_url>/api/solana-pay/icon.svg", "attribution": {...}}`.
   - `POST /api/solana-pay/{invoice_id}` accepts `{"account": "<customer_pubkey>"}` and builds one of two real unsigned transactions:
     - **Path A — Direct USDC (`direct_usdc_transfer_checked_memo`):** Resolves the payer's initialized USDC ATA via `getTokenAccountsByOwner`, fetches `getLatestBlockhash` (`commitment: confirmed`), and serializes a pure-Python Solana Legacy Transaction (`compile_legacy_transaction`) containing:
       1. `SPL Token TransferChecked` (`[12u8, u64 LE raw_usdc, 6u8]`) from `payer_usdc_ata` -> `merchant_usdc_ata`
       2. `SPL Memo v2` (`MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr`) with UTF-8 `PebblePay:<invoice_id>`
       Static account keys are ordered strictly per Solana message specification (`writable signers -> readonly signers -> writable non-signers -> readonly non-signers`), prefixed with compact-u16 signature count and empty 64-byte signature slot(s).
     - **Path B — Non-USDC Atomic Swap (`atomic_jupiter_exact_out_to_merchant_usdc` / `atomic_jupiter_exact_in_to_merchant_usdc`):** Requests a fresh Jupiter quote and calls `POST /swap/v1/swap` with:
       ```json
       {
         "quoteResponse": "<live_jupiter_quote>",
         "userPublicKey": "<payer_account>",
         "destinationTokenAccount": "<merchant_usdc_ata>",
         "wrapAndUnwrapSol": true,
         "dynamicComputeUnitLimit": true
       }
       ```
       Returning Jupiter v6's (`JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4`) real unsigned versioned base64 `swapTransaction`.

### 6.2 Honest Mainnet Dry-Run Simulation Taxonomy (`POST /api/invoices/{invoice_id}/simulate`)

Submits the unsigned base64 transaction to live Solana Mainnet RPC `simulateTransaction` with `{"encoding": "base64", "sigVerify": false, "replaceRecentBlockhash": true}`. PebblePay enforces four explicit, non-fabricated outcomes:

| `simulation_status` | Meaning | Observed Live Benchmark Example |
| :--- | :--- | :--- |
| `mainnet_direct_usdc_sim_pass` | Direct SPL `USDC TransferChecked + SPL Memo v2` simulated with `err: null` on Mainnet. | `USDC`: `22,270 CU`, `335 B`, Slot `#477,223,894` |
| `mainnet_atomic_usdc_sim_pass` | Jupiter v6 atomic swap to `merchant_usdc_ata` simulated with `err: null` (`JUP6` invoked in logs). | `SOL` (`72,158 CU`), `JUP` (`112,969 CU`), `BONK` (`121,421 CU`), `WIF` (`178,472 CU`), `RAY` (`144,708 CU`) |
| `unsigned_swap_built_payer_balance_needed` | Real unsigned transaction was constructed with valid `swap_tx_bytes` and `last_valid_block_height`, but Mainnet simulation returned an on-chain error (e.g. `Custom: 6025`) because the demo payer wallet lacks sufficient input token balance. Never faked as passing. | `GLDx`: `541 B` tx built, `1,157 CU`, `InstructionError [1, Custom: 6025]` at Slot `#477,223,980` |
| `blocked_by_guardrail` | Consumer guardrail blocked an unsafe/illiquid token before any transaction build or RPC call. | `ZOTH`: `0 CU`, `0 B`, `simulated_on_mainnet: false` |

### 6.3 Dual-Program Wallet Pay-Options Inspector

`GET /api/wallet/{wallet_address}/pay-options?currency=<CODE>&amount=<NUM>` queries live Solana Mainnet RPC:
1. `getBalance` for native `SOL` (mapped to `WSOL_MINT`, reserving a **`0.005 SOL`** fee/rent buffer before checking bill coverage).
2. `getTokenAccountsByOwner` (`jsonParsed`) for **`SPL Token`** (`TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA`).
3. `getTokenAccountsByOwner` (`jsonParsed`) for **`Token-2022`** (`TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb`), enabling live detection of xStock RWA holdings (`GLDx`, `TSLAx`, `NVDAx`, `SPCXx`, `BRK.Bx`).

Each held catalog token is evaluated through the checkout quote and guardrail engine, then sorted by `(can_cover_bill desc, guardrail_status READY > CAUTION > BLOCKED, estimated_total_fiat asc)`, flagging the lowest-cost safe option as `is_best_value: true`. If RPC is unreachable, the endpoint returns `rpc_live: false` and an empty list rather than fabricating balances.

---

## 7. Security Controls & Operational Hardening

- **Zero Secret Leakage (`ApiTierInfo`):** Environment keys (`COINGECKO_PRO_API_KEY`, `COINGECKO_DEMO_API_KEY`) are read only inside `_coingecko_request_headers()` during outbound requests and are never stored on dataclasses, state objects, or JSON payloads.
- **Strict Solana Base58 Validation:** `is_valid_solana_pubkey()` enforces length `32`–`44`, strict Base58 alphabet membership, and exact `32`-byte decoded length on all wallet, payer, and merchant inputs (HTTP `422` on invalid input).
- **Evidence & Static Asset Path-Traversal Protection:** `/api/evidence/{filename}` rejects `/`, `\`, `..`, dotfiles, non-whitelisted extensions (only `.png`, `.json`, `.csv`), and any resolved path failing `target.is_relative_to(EVIDENCE_DIR.resolve())`. Web assets (`index.html`, `styles.css`, `app.js`) apply the same `is_relative_to(WEB_DIR.resolve())` guard.
- **Bounded Memory State:** `InvoiceStore` enforces an `OrderedDict` LRU cap of `200` invoices to prevent unbounded memory growth.
- **Non-Browser RPC User-Agent:** All outbound Solana Mainnet RPC, CoinGecko, GeckoTerminal, and Jupiter calls send `User-Agent: PebblePay/1.0` (avoiding public RPC HTTP `403` rejections triggered by browser-spoofed headers).
- **Rent-Exempt / Funded Account Discipline:** The default demo merchant wallet (`86xCnPeV69n6t3DnyGvkKobf9FdN2H9oiVDdaMpo2MMY`) uses a live pre-initialized Mainnet USDC ATA (`9SHQTA66Ekh7ZgMnKWsjxXk6DwXku8przs45E8bcEe38`), avoiding uninitialized destination ATA failures during atomic Jupiter settlement.

---

## 8. Known Limitations & Settlement Boundaries

1. **Non-Custodial Dry-Run Verification (No Server-Side Signing):** PebblePay never holds private keys, never signs transactions, and never broadcasts real funds on a user's behalf. Clicking *Verify on Solana Mainnet (Dry-Run)* runs read-only RPC `simulateTransaction`; real funds move only when a customer scans the Solana Pay QR code and signs inside their own wallet (Phantom, Solflare, Backpack).
2. **Localhost vs Public HTTPS for Mobile Solana Pay Scanners:** Mobile Solana Pay wallets require a publicly reachable HTTPS origin for `solana:https://.../api/solana-pay/{id}` Transaction Requests (whereas standard Transfer Request URIs `solana:<merchant>?amount=...&spl-token=...` scan directly from localhost). Running behind a standard HTTPS reverse proxy or tunnel immediately makes Transaction Request QRs scannable from mobile phones.
3. **In-Memory Invoice Store & Catalog Scope:** `InvoiceStore` is an in-memory LRU (`max_items = 200`, non-persistent across server restarts), and `CatalogStore.find_token()` validates against the 17 Mainnet-verified catalog mints (`10` SPL + `5` Token-2022 RWAs + `2` safety-test mints), rejecting unrecognized mints with HTTP `404` rather than quoting unverified tokens without an on-demand verification pipeline.
4. **Token-2022 RWA `ExactIn_fallback` Over-Delivery Buffer:** Because Jupiter Lite v1 does not expose `ExactOut` for Token-2022 xStock pools, `ExactIn_fallback` calibrates slightly above exact bill value (e.g., `13.5373`–`13.5504 USDC` on a `13.5305 USDC` bill — less than `0.15%` variance) so merchants are never underpaid.
5. **Pre-Initialized Merchant USDC ATA Requirement:** For atomic Jupiter `destinationTokenAccount` settlement, custom merchant wallets must already have an initialized USDC Associated Token Account on Solana Mainnet (otherwise `POST /api/invoices` falls back to the verified demo merchant USDC ATA for dry-run demonstration).

---

**[Data provided by CoinGecko](https://www.coingecko.com/en/api)** | **[On-chain data provided by GeckoTerminal](https://www.geckoterminal.com)**
