# PebblePay — Pay With Any Solana Token

> **[Data provided by CoinGecko](https://www.coingecko.com/en/api)** | **[On-chain data provided by GeckoTerminal](https://www.geckoterminal.com)** | **License:** [MIT](LICENSE)
>
> **Track:** Long Tail: Consumer Apps with CoinGecko Data (Superteam Earn x CoinGecko API)
> **Track Lens:** *"Could someone new to crypto use it without help?"* — *"If they mainly use it to do something, enter Consumer."*

**PebblePay** is a jargon-free, multi-fiat Solana Pay consumer checkout and merchant point-of-sale web app. Merchants price everyday bills in **9 local currencies** (`USD`, `EUR`, `GBP`, `CAD`, `AUD`, `JPY`, `MYR`, `NGN`, `PHP`) and settle in **exact USDC**, while customers pay with **17 Mainnet-verified Solana tokens** — **10 everyday SPL tokens** (`USDC`, `SOL`, `JUP`, `BONK`, `WIF`, `RAY`, `PYTH`, `JTO`, `RENDER`, `HNT`), **5 live-verified Token-2022 xStock RWAs** (`GLDx`, `TSLAx`, `NVDAx`, `SPCXx`, `BRK.Bx`), plus **2 live guardrail safety-test mints** (`Pixel`, `ZOTH`) and a Base58 mint lookup field — protected before checkout by a plain-English **Green / Amber / Red Consumer Safety Guardrail**.

Instead of asking newcomers to decode slippage charts, DEX routes, or mint authorities, PebblePay answers three everyday questions on one calm screen:

1. **What does this bill cost in my token?** Live CoinGecko multi-fiat FX converts `€12.50` to exact `$13.5305 USDC`, and Jupiter Lite v1 `ExactOut` (with calibrated `ExactIn_fallback` for Token-2022 RWAs) quotes the exact customer spend and conversion overhead in local currency.
2. **Is this token safe to spend right now?** Batched GeckoTerminal liquidity depth, order-to-pool share, wash-trade volume-to-reserve integrity, and Jupiter execution shortfall are compressed into a plain-English **Ready / Caution / Blocked** verdict that pauses the QR code on thin or drained pools and offers a one-click switch to a safer token.
3. **Will this payment actually work on Solana Mainnet?** Every invoice ships with standards-compliant **Solana Pay Transfer & Transaction Request SVG QR codes** and a one-click **Mainnet Preflight Dry-Run** (`simulateTransaction`) proving compute units, network fee (`< $0.001`), and merchant USDC destination without moving real funds.

---

## Settlement Transparency (Three Clear Stages)

PebblePay enforces strict honesty between quoting, unsigned transaction construction, and Mainnet dry-run verification:

| Stage | Endpoint / Mechanism | What Actually Happens | Real Funds Moved? |
| :--- | :--- | :--- | :--- |
| **1. Live Quote & FX** | `POST /api/quote` | Live CoinGecko 9-fiat FX + single-batch GeckoTerminal liquidity reserves + live Jupiter Lite v1 `ExactOut` / `ExactIn_fallback` quote + 5-check guardrail. | **No** (read-only quote) |
| **2. Unsigned Solana Pay Transaction Request** | `POST /api/solana-pay/{invoice_id}` | Returns a **real unsigned Solana transaction**: either a Jupiter v6 atomic swap-to-merchant-USDC transaction with `destinationTokenAccount = merchant_usdc_ata`, or a direct SPL `USDC TransferChecked + SPL Memo v2` legacy transaction when paying USDC. Ready for Phantom, Solflare, or Backpack signing. | **No** (unsigned until wallet signs) |
| **3. Live Mainnet Dry-Run Simulation** | `POST /api/invoices/{invoice_id}/simulate` | Submits the real unsigned transaction to live Solana Mainnet RPC `simulateTransaction` (`sigVerify: false`, `replaceRecentBlockhash: true`) to verify compute units, logs, and destination settlement. Never fabricates `err: null` when a demo payer lacks balance. | **No** (strict dry-run) |

---

## Verified Live Solana Mainnet Benchmark Scorecard

Captured live with **zero paid API keys** (`api_tier: public_zero_key`) on **`2026-12-04T03:33:14Z`** at Solana Mainnet **Slot `#477,223,741`** (`SOL = $68.75`, `USDC = $0.999254`). Full machine-readable evidence is stored in [docs/evidence/pebblepay-benchmark.json](docs/evidence/pebblepay-benchmark.json) and [docs/evidence/pebblepay-benchmark.csv](docs/evidence/pebblepay-benchmark.csv).

- **On-Chain Verification:** **`17/17`** tokens verified live via batched Solana Mainnet `getMultipleAccounts` (`jsonParsed`, `0` dropped): `10` SPL everyday tokens, `5` Token-2022 xStock RWAs (`GLDx`, `TSLAx`, `NVDAx`, `SPCXx`, `BRK.Bx`), and `2` real guardrail stress tokens (`Pixel`, `ZOTH`).
- **Flagship Everyday Bill:** **Café Lumi (Paris)** — `2x Flat White + Almond Croissant` priced at **`€12.50`** = **`$13.52`** (`$13.5204 USD`) = **`13.53054 USDC`** exact merchant settlement.
- **Traditional Card Benchmark (`2.9% + $0.30`):** **`$0.6921`** (`€0.6399` / **`5.12%`** of the `€12.50` bill).
- **Guardrail Outcomes:** **`15/15`** liquid everyday & xStock RWA tokens rated **`READY`** (`0.0025%` to `0.6265%` total extra cost, saving `€0.56`–`€0.64` per bill vs card); **`2/2`** unsafe stress tokens (`Pixel` and `ZOTH`) automatically **`BLOCKED`** before checkout.
- **Live Mainnet Dry-Run Simulation:** **`6/6`** funded everyday tokens (`USDC`, `SOL`, `JUP`, `BONK`, `WIF`, `RAY`) passed live `simulateTransaction` (`err: null`, `5,000` lamports / `$0.000344` fee); **`GLDx`** built a real `541`-byte unsigned Jupiter v6 swap targeting the merchant USDC ATA and honestly reported `unsigned_swap_built_payer_balance_needed` because the public demo payer holds zero `GLDx`; **`ZOTH`** was stopped pre-simulation as `blocked_by_guardrail` (`0 CU`).

### 1. Flagship `€12.50` Café Lumi Checkout Across All 17 Live-Verified Tokens

| Token | Category / Program | Swap Mode | Customer Spends | Merchant Out (USDC) | Pool Reserve (USD) | Extra Cost (USD / %) | Savings vs Card (`€0.64`) | Guardrail | Route Venues |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :--- |
| **USDC** | Everyday (SPL) | `direct_usdc` | `13.5305` | `13.530540` | `$303,827,971` | `$0.0003` (`0.0025%`) | `+€0.64` | **READY** | Direct SPL USDC Transfer |
| **NVDAx** | RWA (Token-2022) | `ExactIn_fallback` | `0.092517` | `13.550386` | `$4,382,904` | `$0.0041` (`0.0302%`) | `+€0.64` | **READY** | GoonFi V2 |
| **BRK.Bx** | RWA (Token-2022) | `ExactIn_fallback` | `0.023560` | `13.537310` | `$191,761` | `$0.0092` (`0.0680%`) | `+€0.63` | **READY** | Whirlpool |
| **GLDx** | RWA (Token-2022) | `ExactIn_fallback` | `0.039965` | `13.538502` | `$874,292` | `$0.0112` (`0.0832%`) | `+€0.63` | **READY** | Whirlpool |
| **TSLAx** | RWA (Token-2022) | `ExactIn_fallback` | `0.032544` | `13.537306` | `$1,748,189` | `$0.0141` (`0.1043%`) | `+€0.63` | **READY** | Whirlpool |
| **SOL** | Everyday (SPL) | `ExactOut` | `0.196931` | `13.530540` | `$16,086,467,121` | `$0.0189` (`0.1399%`) | `+€0.62` | **READY** | Raydium CLMM |
| **HNT** | Everyday (SPL) | `ExactOut` | `70.6655` | `13.530540` | `$197,408` | `$0.0193` (`0.1425%`) | `+€0.62` | **READY** | Raydium, PancakeSwap |
| **BONK** | Everyday (SPL) | `ExactOut` | `6,606,594.19` | `13.530540` | `$1,367,135` | `$0.0234` (`0.1732%`) | `+€0.62` | **READY** | Whirlpool, Raydium CLMM |
| **SPCXx** | RWA (Token-2022) | `ExactIn_fallback` | `0.099145` | `13.537334` | `$2,107,003` | `$0.0244` (`0.1804%`) | `+€0.62` | **READY** | Byreal, GoonFi V2 |
| **WIF** | Everyday (SPL) | `ExactOut` | `99.0711` | `13.530540` | `$2,639,450` | `$0.0299` (`0.2215%`) | `+€0.61` | **READY** | Whirlpool |
| **JTO** | Everyday (SPL) | `ExactOut` | `65.9550` | `13.530540` | `$699,549` | `$0.0342` (`0.2532%`) | `+€0.61` | **READY** | Whirlpool |
| **PYTH** | Everyday (SPL) | `ExactOut` | `294.5040` | `13.530540` | `$662,689` | `$0.0411` (`0.3040%`) | `+€0.60` | **READY** | Whirlpool, PancakeSwap |
| **RAY** | Everyday (SPL) | `ExactOut` | `10.5132` | `13.530540` | `$7,289,761` | `$0.0419` (`0.3099%`) | `+€0.60` | **READY** | Raydium, Whirlpool |
| **JUP** | Everyday (SPL) | `ExactOut` | `57.7086` | `13.530540` | `$3,248,724` | `$0.0515` (`0.3810%`) | `+€0.59` | **READY** | Whirlpool |
| **RENDER** | Everyday (SPL) | `ExactOut` | `11.0608` | `13.530540` | `$402,018` | `$0.0847` (`0.6265%`) | `+€0.56` | **READY** | Raydium CLMM, PancakeSwap |
| **Pixel** | Safety Test (Token-2022) | `ExactIn_fallback` | `6,664,148.35` | `13.536487` | `$1,544.52` | `$0.2712` (`2.0062%`) | Blocked | **BLOCKED** | Pump.fun, BisonFi (thin pool `< $25K`) |
| **ZOTH** | Safety Test (SPL) | `ExactIn_fallback` | `3,461,804.80` | **`0.008565`** | **`$0.0083`** | **`$13.5122` (`99.9392%`)** | **Saved `€12.49` loss** | **BLOCKED** | Meteora DAMM v2, Quantum (drained wash-trade pool) |

> **Real Consumer Protection Caught Live:** `ZOTH` reported `$11,987,224.52` in 24h DEX volume on only `$0.0083` of actual pool reserve. Attempting to pay a `€12.50` coffee bill with `ZOTH` would return just `$0.0086 USDC` (`99.939%` total value loss). PebblePay detects the drained wash-trade pool anomaly and delivery shortfall, blocks checkout, veils the QR code, and offers a one-click switch to `USDC`.

### 2. Six Global Multi-Fiat Merchant Presets (`98.4%–99.0%` Fee Reduction vs Card)

| Merchant & City | Local Bill | USD Equiv. | Exact Merchant USDC | Card Fee (`2.9% + $0.30`) | SOL ExactOut Fee | GLDx RWA Fee | Direct USDC Fee | SOL Fee Reduction |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Café Lumi** — Paris (`EUR`) | `€12.50` | `$13.52` | `13.5305 USDC` | `$0.6921` (`€0.64`) | `$0.0101` (`0.075%`) | `$0.0113` (`0.083%`) | `$0.0003` | **`98.54%`** |
| **Daunt Books** — London (`GBP`) | `£18.00` | `$23.34` | `23.3527 USDC` | `$0.9767` (`£0.75`) | `$0.0154` (`0.066%`) | `$0.0193` (`0.083%`) | `$0.0003` | **`98.42%`** |
| **Ichiran Ramen** — Tokyo (`JPY`) | `¥1,800` | `$11.20` | `11.2045 USDC` | `$0.6247` (`¥100.43`) | `$0.0068` (`0.061%`) | `$0.0096` (`0.086%`) | `$0.0003` | **`98.91%`** |
| **Kola Design** — Lagos (`NGN`) | `₦25,000` | `$18.43` | `18.4470 USDC` | `$0.8346` (`₦1,131.87`) | `$0.0097` (`0.053%`) | `$0.0157` (`0.085%`) | `$0.0003` | **`98.84%`** |
| **Makati Fresh** — Manila (`PHP`) | `₱850.00` | `$13.28` | `13.2896 USDC` | `$0.6851` (`₱43.85`) | `$0.0085` (`0.064%`) | `$0.0114` (`0.086%`) | `$0.0003` | **`98.76%`** |
| **Driftwood Roasters** — NYC (`USD`) | `$9.50` | `$9.50` | `9.5071 USDC` | `$0.5755` (`$0.58`) | `$0.0056` (`0.059%`) | `$0.0082` (`0.086%`) | `$0.0003` | **`99.03%`** |

*(Additional supported currencies in `/api/catalog`: `CAD` `C$`, `AUD` `A$`, `MYR` `RM` — 9 everyday currencies total.)*

### 3. Live Solana Mainnet `simulateTransaction` Dry-Run Settlement Proof (8 Tokens)

All simulations targeted live Merchant USDC ATA `9SHQTA66Ekh7ZgMnKWsjxXk6DwXku8przs45E8bcEe38` (merchant wallet `86xCnPeV69n6t3DnyGvkKobf9FdN2H9oiVDdaMpo2MMY`) using funded public demo payer `9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM`. **Zero real funds moved.**

| Token | Simulation Status | On-Chain Error | Mainnet Slot | Compute Units | Base Fee | Tx Bytes | Settlement Mode & JUP6 Invoked |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| **USDC** | `mainnet_direct_usdc_sim_pass` | `null` | `477,223,894` | `22,270 CU` | `5,000` (`$0.000344`) | `335 B` | `direct_usdc_transfer_checked_memo` (JUP6: No) |
| **SOL** | `mainnet_atomic_usdc_sim_pass` | `null` | `477,223,908` | `72,158 CU` | `5,000` (`$0.000344`) | `551 B` | `atomic_jupiter_exact_out_to_merchant_usdc` (JUP6: Yes) |
| **JUP** | `mainnet_atomic_usdc_sim_pass` | `null` | `477,223,918` | `112,969 CU` | `5,000` (`$0.000344`) | `710 B` | `atomic_jupiter_exact_out_to_merchant_usdc` (JUP6: Yes) |
| **BONK** | `mainnet_atomic_usdc_sim_pass` | `null` | `477,223,928` | `121,421 CU` | `5,000` (`$0.000344`) | `710 B` | `atomic_jupiter_exact_out_to_merchant_usdc` (JUP6: Yes) |
| **WIF** | `mainnet_atomic_usdc_sim_pass` | `null` | `477,223,955` | `178,472 CU` | `5,000` (`$0.000344`) | `927 B` | `atomic_jupiter_exact_out_to_merchant_usdc` (JUP6: Yes) |
| **RAY** | `mainnet_atomic_usdc_sim_pass` | `null` | `477,223,969` | `144,708 CU` | `5,000` (`$0.000344`) | `833 B` | `atomic_jupiter_exact_out_to_merchant_usdc` (JUP6: Yes) |
| **GLDx** | `unsigned_swap_built_payer_balance_needed` | `InstructionError [1, Custom: 6025]` | `477,223,980` | `1,157 CU` | `5,000` (`$0.000344`) | `541 B` | `atomic_jupiter_exact_in_to_merchant_usdc` (JUP6: Yes; real `541 B` unsigned tx built for `lastValidBlockHeight=455234830`; demo payer holds `0 GLDx`) |
| **ZOTH** | `blocked_by_guardrail` | `GuardrailBlocked` | `477,223,741` | `0 CU` | `0` (`$0.00`) | `0 B` | `blocked_unsafe_token` (blocked before tx build or simulation) |

---

## How CoinGecko API is Used

CoinGecko and GeckoTerminal are the core pricing, foreign-exchange, and consumer-protection engines of PebblePay ([src/pebblepay/pricing_engine.py](src/pebblepay/pricing_engine.py)):

1. **3-Tier Zero-Leak Adapter (`pro` -> `demo` -> `public_zero_key`)**:
   - `detect_coingecko_tier()` auto-detects `COINGECKO_PRO_API_KEY` (`https://pro-api.coingecko.com/api/v3`, header `x-cg-pro-api-key`), `COINGECKO_DEMO_API_KEY` (`https://api.coingecko.com/api/v3`, header `x-cg-demo-api-key`), or runs completely zero-key against the public CoinGecko v3 API.
   - Strict secret isolation: `ApiTierInfo` stores only tier label, base URL, and a boolean `has_key` — never raw credentials — guaranteeing keys can never appear in `/api/health`, `/api/catalog`, logs, or tracebacks.
2. **Multi-Currency Fiat FX & USDC Peg Anchor (`GET /simple/price`)**:
   - Fetches live 9-currency fiat conversion rates (`usd,eur,gbp,cad,aud,jpy,myr,ngn,php`), token USD spot prices, and 24-hour price changes in **one batched call** across all CoinGecko-listed catalog assets.
   - Anchors fiat conversion to CoinGecko's live `usd-coin` rate (`usdc_usd = $0.999254` at capture) so a merchant's `€12.50` or `₦25,000` invoice settles to the exact micro-USDC raw integer required on-chain.
3. **Single-Call Batched GeckoTerminal On-Chain Liquidity & Spam-Pool Protection**:
   - Queries **all 17 mints in a single HTTP request** via GeckoTerminal v2 `GET /networks/solana/tokens/multi/{mints}` (avoiding per-token `/search/pools` request bursts that trigger HTTP `429`), extracting `price_usd`, `total_reserve_in_usd`, `volume_usd.h24`, `decimals`, and `coingecko_coin_id`.
   - **Canonical Major-Token Spam-Pool Protection**: During live Mainnet testing of `/networks/solana/tokens/multi/{mints}?include=top_pools`, spoofed pools occasionally surfaced on WSOL/USDC. PebblePay protects consumers by using CoinGecko `/simple/price` as the canonical FX/price reference for major tokens while using GeckoTerminal's token-level `total_reserve_in_usd` and `volume_usd.h24` to enforce pool depth (`$25K` block / `$100K` caution), order-to-pool share (`0.5%` / `2.0%`), and drained wash-trade pool detection (`reserve < $1,000` with `24h volume > $50,000`, catching `ZOTH` live).
4. **Rate-Limit Resilience & Transparent Snapshot Fallback**:
   - Bounded HTTP `429` retry with `Retry-After` backoff (`_get_with_retry`), `CatalogStore` TTL caching (default `180s` snapshot TTL, configurable down to `60s`), and an honest recorded live Mainnet snapshot (`data/live_consumer_snapshot.json`) so offline tests and public demos remain fast and deterministic without fabricating prices.

---

## How Solana is Used

Solana is the live settlement, routing, wallet-inspection, and preflight-verification layer ([src/pebblepay/checkout_router.py](src/pebblepay/checkout_router.py), [src/pebblepay/solana_pay.py](src/pebblepay/solana_pay.py), [src/pebblepay/qr_svg.py](src/pebblepay/qr_svg.py)):

1. **Live Jupiter Lite v1 `ExactOut` & Calibrated `ExactIn_fallback` Quoting**:
   - Primary path calls `GET https://lite-api.jup.ag/swap/v1/quote?swapMode=ExactOut` locked to the merchant's exact micro-USDC `amount` (`13,530,540` raw USDC for `€12.50`), returning exact customer token spend, worst-case slippage ceiling (`otherAmountThreshold`), price impact, and DEX route venues (`Raydium CLMM`, `Whirlpool`, `PancakeSwap`, etc.), backed by a `20s` quote cache so `/api/quote -> /api/invoices` avoids redundant calls.
   - Automatic calibrated `ExactIn_fallback` handles Token-2022 xStock RWAs (`GLDx`, `TSLAx`, `NVDAx`, `SPCXx`, `BRK.Bx`) and thin AMMs that lack direct `ExactOut` routes, performing a single-pass calibration when initial output is slightly below exact merchant USDC.
2. **Real Unsigned Atomic Swap-to-Merchant-USDC & Direct USDC + SPL Memo Transactions**:
   - For non-USDC payments, `POST /api/solana-pay/{invoice_id}` calls live Jupiter `POST /swap/v1/swap` with `destinationTokenAccount = merchant_usdc_ata`, `wrapAndUnwrapSol = true`, and `dynamicComputeUnitLimit = true` — building a real unsigned Jupiter v6 (`JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4`) transaction that swaps the customer's token atomically straight into the merchant's USDC Associated Token Account.
   - For direct USDC payments, a pure-Python Solana Legacy Transaction wire serializer compiles `SPL Token TransferChecked` + `SPL Memo v2` (`MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr`) carrying `PebblePay:<invoice_id>`.
3. **Spec-Compliant Solana Pay Protocol + Zero-Dependency Pure-Python ISO QR Codes**:
   - Generates both **Solana Pay Transfer Request URIs** (`solana:<merchant>?amount=...&spl-token=<USDC_MINT>&reference=<base58>&label=...&message=...&memo=...`) and **Solana Pay Transaction Request endpoints** (`GET` & `POST /api/solana-pay/{invoice_id}`).
   - Renders crisp vector SVG QR codes using a pure-Python ISO/IEC 18004 Byte Mode Level M (Versions `1`–`16`, up to `450` UTF-8 bytes) Reed-Solomon GF(256) encoder with zero external QR libraries.
4. **Live Solana Mainnet RPC Verification, Dual-Program Wallet Scan & Dry-Run Proofs**:
   - Verifies all `17/17` mints live via batched `getMultipleAccounts` (`jsonParsed`) and `getSlot` (using clean `User-Agent: PebblePay/1.0`).
   - Scans any customer wallet via `getBalance` + `getTokenAccountsByOwner` across **both** `SPL Token` (`Tokenkeg...`) and `Token-2022` (`TokenzQd...`) programs to rank the cheapest tokens the user already holds that can cover the bill (leaving a `0.005 SOL` fee/rent buffer on native SOL).
   - Executes live Mainnet `simulateTransaction` dry-runs returning real Mainnet slot, compute units consumed, `5,000`-lamport base fee, and program logs.

---

## Visual Walkthrough & Demo Video

- **Narrated Demo Video (`02:39` / `159.17s`, `1920x1080 @ 30fps`, `-14.03 LUFS`, `9.81 MB`, `< 3:00`):** [demo/demo-video.mp4](demo/demo-video.mp4) | Subtitles: [demo/demo-video.srt](demo/demo-video.srt) | Script: [demo/demo-script.md](demo/demo-script.md)

### 1. Customer Checkout — Ready to Pay (`€12.50` Café Lumi with `SOL` in Light Mode)
![PebblePay Customer Checkout Ready Light](demo/screenshots/01-checkout-ready-light.png)
*Light-first consumer checkout showing live CoinGecko FX (`€12.50` = `13.53 USDC`), instant `READY TO PAY` guardrail verdict, extra conversion cost and savings vs traditional credit card fees, 3-token cheapest quick-compare bar, scannable Solana Pay SVG QR code, and one-click Mainnet preflight check.*

### 2. Consumer Safety Guardrail — Automatic Block on Drained Wash-Trade Pool (`ZOTH`)
![PebblePay Consumer Guardrail Blocked Light](demo/screenshots/02-guardrail-blocked-light.png)
*When `ZOTH` (`$0.0083` pool reserve, `99.939%` loss trap) is selected under Safety Test, PebblePay blocks checkout in plain English, veils the QR code (`Paused for safety`), warns `Unsafe / No exit liquidity`, and provides a one-click `Switch to USDC & save €12.49` recovery button.*

### 3. Merchant Point-of-Sale — Create a Local-Currency Bill (`£18.00` GBP -> Exact `$23.35 USDC`)
![PebblePay Merchant POS Light](demo/screenshots/03-merchant-pos-light.png)
*Two-click merchant cashier mode across all 9 currencies (custom radio pills, zero native dropdowns), live CoinGecko FX preview (`1 GBP = $1.296404`), instant Solana Pay Swap-to-USDC & Direct USDC SVG QR codes, shareable invoice URL, and one-click `Preview as Customer`.*

### 4. Verified Mainnet Dry-Run Receipt & Progressive-Disclosure Transparency Drawer
![PebblePay Mainnet Verified Route Drawer Light](demo/screenshots/04-mainnet-verified-route-light.png)
*Live Solana Mainnet `simulateTransaction` receipt (`JUP6 Atomic Swap`, `72,183 CU`, zero real funds moved) paired with the slide-over transparency drawer revealing all 5 guardrail checks, exact `0.5%` worst-case slippage ceiling, DEX route venues, merchant USDC ATA, and Solana Pay reference key.*

### 5. Dark Mode Checkout — Paying a Paris Coffee Bill With Tokenized Gold (`GLDx` Token-2022 RWA)
![PebblePay Dark Mode GLDx RWA Checkout](demo/screenshots/05-checkout-dark.png)
*Theme-matched dark mode paying `€12.50` with live-verified Token-2022 Gold xStock (`GLDx`) at near-zero spread while settling exact `$13.54 USDC` to the merchant.*

### 6. Live Mainnet Benchmark Editorial Charts (`1600x900`)

![Consumer Checkout Cost and Guardrail Safety Map](docs/evidence/consumer_checkout_cost_and_guardrails.png)
*Panel A: All 15 verified SPL & Token-2022 xStock RWA tokens cost `0.003%`–`0.63%` vs `5.12%` traditional card fees on `€12.50`. Panel B: Log-reserve vs cost guardrail map isolating `Pixel` (`$1.5K` thin pool) and `ZOTH` (`$0.008` drained pool, `99.9%` loss) in the Red Blocked Zone.*

![Global Multi-Fiat Savings and Mainnet Dry-Run Proofs](docs/evidence/multifiat_solana_pay_comparison.png)
*Panel A: `98.4%–99.0%` fee reduction across all 6 global local-currency merchants (`EUR`, `GBP`, `JPY`, `NGN`, `PHP`, `USD`). Panel B: Live Solana Mainnet `simulateTransaction` compute-unit proofs for 6 passing everyday tokens, honest `GLDx` `541 B` unsigned tx build, and `ZOTH` guardrail block (`0 CU`).*

---

## Quickstart

Requires **Python `>= 3.11`**. Works out of the box with **zero paid API keys**.

```bash
# 1. Clone and enter the repository
git clone <PUBLIC_GITHUB_REPO_URL>
cd long-tail-consumer-solana

# 2. Install editable package with dev dependencies
pip install -e ".[dev]"

# 3. Optional: copy .env.example to .env (all keys are optional — public zero-key works immediately)
cp .env.example .env

# 4. Launch the PebblePay server (default http://127.0.0.1:8088)
pebblepay-server
# or:
uvicorn pebblepay.api:app --host 127.0.0.1 --port 8088
```

Open **`http://127.0.0.1:8088`** in your browser to use both **Pay Checkout** and **Create a Bill** modes.

### Environment Variables ([.env.example](.env.example))

| Variable | Required? | Default / Behavior |
| :--- | :--- | :--- |
| `COINGECKO_PRO_API_KEY` | Optional | Enables Tier 1 CoinGecko Pro API (`pro-api.coingecko.com/api/v3`). Never exposed in responses or logs. |
| `COINGECKO_DEMO_API_KEY` | Optional | Enables Tier 2 CoinGecko Demo API (`api.coingecko.com/api/v3`, `30 RPM`). |
| *(no CoinGecko key set)* | Default | Zero-key public CoinGecko v3 + single-batch GeckoTerminal v2 + recorded Mainnet snapshot fallback. |
| `SOLANA_RPC_URL` | Optional | `https://api.mainnet-beta.solana.com` |
| `JUPITER_QUOTE_URL` | Optional | `https://lite-api.jup.ag/swap/v1/quote` (swap URL derived as `/swap`) |
| `PEBBLEPAY_HOST` / `PEBBLEPAY_PORT` | Optional | `127.0.0.1` / `8088` |

### Run Tests & Re-Run Live Mainnet Benchmark

```bash
# Offline-deterministic unit & API test suite (31 tests, zero network required)
pytest tests/test_pebblepay.py -q

# Re-capture live CoinGecko FX, GeckoTerminal liquidity, Jupiter quotes,
# live Mainnet simulateTransaction proofs, CSV/JSON evidence, and both 1600x900 charts
python benchmarks/run_checkout_benchmark.py
```

---

## REST API & Solana Pay Endpoints

| Method & Path | Description |
| :--- | :--- |
| `GET /` | Serves the light-first / dark-capable Consumer Checkout & Merchant POS UI (`web/index.html`, `/styles.css`, `/app.js`). |
| `GET /api/health` | Service health, active CoinGecko tier (`pro` / `demo` / `public_zero_key`, zero secrets), live Mainnet slot, 9 currencies, token count, attribution. |
| `GET /api/catalog` | Returns 9 live fiat FX rates, 6 merchant presets, 17 Mainnet-verified tokens (10 SPL + 5 xStock RWAs + 2 safety tests), and 2 Mainnet demo wallets. |
| `POST /api/quote` | Computes multi-fiat conversion, live Jupiter `ExactOut` / `ExactIn_fallback` quote, 5-check guardrail verdict, card-fee savings, and top-4 cheapest alternatives. |
| `POST /api/invoices` | Creates a checkout invoice (`pp_<12hex>`, 200-item bounded LRU), derives deterministic Solana Pay `reference_pubkey`, resolves `merchant_usdc_ata`, and renders both SVG QRs. |
| `GET /api/invoices/{invoice_id}` | Fetches a previously created invoice record. |
| `GET /api/solana-pay/{invoice_id}` | Solana Pay Transaction Request metadata (`label`, `icon`, `attribution`). |
| `POST /api/solana-pay/{invoice_id}` | Accepts `{"account": "<payer_pubkey>"}` and returns a real unsigned base64 transaction (Jupiter v6 atomic swap to `merchant_usdc_ata`, or direct SPL `USDC TransferChecked + SPL Memo v2`). |
| `POST /api/invoices/{invoice_id}/simulate` | Runs honest live Solana Mainnet `simulateTransaction` dry-run verification returning slot, compute units, fee, logs, and explicit `honesty_note` (zero real funds moved). |
| `GET /api/wallet/{wallet_address}/pay-options` | Scans live Solana Mainnet `SOL` + `SPL Token` + `Token-2022` balances for a wallet and ranks the cheapest safe tokens that can pay the bill. |
| `GET /api/benchmark` | Returns the live Mainnet benchmark evidence JSON. |
| `GET /api/evidence/{filename}` | Path-traversal-hardened endpoint serving `.png`, `.json`, and `.csv` benchmark artifacts from `docs/evidence/`. |

---

## Verification Summary

- **Offline Unit & API Suite:** `pytest tests/test_pebblepay.py -q` — **`31/31` PASS** (ISO QR V1–V16 bit-exactness, Base58 & legacy wire tx serialization, secret-free `ApiTierInfo`, all 9 currencies, RWA Token-2022 quotes, `READY` / `CAUTION` / `BLOCKED` guardrail tiers, Solana Pay `GET`/`POST`, honest `simulateTransaction` status taxonomy, dual-program wallet scan, path-traversal protection, and attribution assertions).
- **End-to-End Browser QA:** Playwright headless verification at `1920x1080` across all 5 captured states (Light Ready, Light Blocked Guardrail, Light Merchant POS, Light Mainnet Verified + Drawer, Dark Mode RWA) with **`0` console errors, `0` uncaught page errors, and `0` failed HTTP requests**.
- **Packaging Check:** `pip install --dry-run -e .` verified clean metadata, `pebblepay-server` console entrypoint, and minimal dependency footprint.

---

## Repository Structure

```text
long-tail-consumer-solana/
├── .env.example                          # Zero-key-ready configuration template
├── LICENSE                               # MIT License
├── README.md                             # Project overview, live scorecard, setup & walkthrough
├── pyproject.toml                        # Package metadata & pebblepay-server CLI entrypoint
├── src/pebblepay/
│   ├── __init__.py                       # Version & canonical CoinGecko/GeckoTerminal attribution
│   ├── api.py                            # FastAPI server, Solana Pay endpoints & path-hardened evidence routes
│   ├── checkout_router.py                # Multi-fiat FX math, Jupiter ExactOut/ExactIn router & 5-check guardrails
│   ├── pricing_engine.py                 # 3-tier CoinGecko adapter, batched GeckoTerminal client & RPC mint verifier
│   ├── qr_svg.py                         # Pure-Python ISO/IEC 18004 V1-V16 ECC-M QR encoder & SVG renderer
│   └── solana_pay.py                     # Solana Pay URIs, legacy tx serializer, Jupiter swap builder & RPC simulator
├── web/
│   ├── index.html                        # 2-mode Consumer Checkout & Merchant POS UI (zero native selects)
│   ├── styles.css                        # Warm Porcelain light-first theme + clean dark mode
│   └── app.js                            # Interactive quote/guardrail/QR/wallet-scanner/dry-run frontend
├── benchmarks/
│   └── run_checkout_benchmark.py         # Live Mainnet benchmark runner & 1600x900 editorial chart generator
├── data/
│   └── live_consumer_snapshot.json       # Recorded live Mainnet catalog & quote fallback snapshot (Slot #477,223,741)
├── tests/
│   └── test_pebblepay.py                 # 31 deterministic offline unit & API tests
├── demo/
│   ├── demo-video.mp4                    # Narrated < 3:00 walkthrough video (1920x1080 @ 30fps)
│   ├── demo-video.srt                    # Synchronized subtitle track
│   ├── demo-script.md                    # Narration & visual cue script
│   └── screenshots/
│       ├── 01-checkout-ready-light.png
│       ├── 02-guardrail-blocked-light.png
│       ├── 03-merchant-pos-light.png
│       ├── 04-mainnet-verified-route-light.png
│       └── 05-checkout-dark.png
└── docs/
    ├── architecture.md                   # System diagrams, exact formulas, QR & protocol specs, limitations
    ├── superteam-submission-draft.md     # Official Superteam Earn submission fields & rubric mapping
    └── evidence/
        ├── pebblepay-benchmark.json
        ├── pebblepay-benchmark.csv
        ├── consumer_checkout_cost_and_guardrails.png
        └── multifiat_solana_pay_comparison.png
```

---

## Documentation & License

- **Technical Architecture & Protocol Specs:** [docs/architecture.md](docs/architecture.md)
- **Superteam Earn Submission Copy:** [docs/superteam-submission-draft.md](docs/superteam-submission-draft.md)
- **License:** Released under the [MIT License](LICENSE).

---

**[Data provided by CoinGecko](https://www.coingecko.com/en/api)** | **[On-chain data provided by GeckoTerminal](https://www.geckoterminal.com)**
