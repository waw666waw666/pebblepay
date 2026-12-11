# PebblePay — Superteam Earn Submission Copy

> **[Data provided by CoinGecko](https://www.coingecko.com/en/api)** | **[On-chain data provided by GeckoTerminal](https://www.geckoterminal.com)** | **License:** [MIT](../LICENSE)
>
> **Track:** Long Tail: Consumer Apps with CoinGecko Data (`https://superteam.fun/earn/listing/long-tail-consumer-apps-with-coingecko-data`)
> **Track Lens:** *"Could someone new to crypto use it without help?"* — *"If they mainly use it to do something, enter Consumer."*

Copy-paste-ready answers for the Superteam Earn submission portal. Replace the bracketed placeholders (`https://github.com/waw666waw666/pebblepay`, `https://github.com/waw666waw666/pebblepay`, `[DEMO_VIDEO_URL]`, `[X_HANDLE]`) before final submission.

---

## Primary Submission Link — Live App or Demo URL

```text
https://github.com/waw666waw666/pebblepay
```

*(If submitting local-first without hosted deployment, point this field to the public GitHub repository or hosted deployment URL and ensure `README.md` Quickstart runs cleanly with zero API keys.)*

---

## Official Superteam Earn Form Fields (1–7)

### 1. Public GitHub repository

```text
https://github.com/waw666waw666/pebblepay
```

### 2. Demo video, up to 3 minutes (YouTube, Loom or X), viewable by anyone with the link

```text
[DEMO_VIDEO_URL]
```

*(Source render in repo: `demo/demo-video.mp4` — `02:39` / `159.17s`, `1920x1080 @ 30fps`, `-14.03 LUFS`, `9.81 MB`, strictly under 3:00 — plus subtitles `demo/demo-video.srt` and script `demo/demo-script.md`.)*

### 3. Project name and one-line pitch

```text
PebblePay — Pay any local-currency bill (9 everyday currencies) with any Solana token (10 SPL tokens + 5 Token-2022 xStock RWAs) while the merchant settles in exact USDC, protected by a plain-English Green/Amber/Red liquidity guardrail.
```

### 4. What role does Coingecko API play in your project?

```text
CoinGecko API and GeckoTerminal on-chain data are the pricing, multi-fiat FX, and consumer-safety backbone of PebblePay — driving every checkout quote and guardrail verdict without exposing jargon to newcomers:

1. Live 9-Currency Multi-Fiat FX & USDC Peg Anchor (CoinGecko v3 GET /simple/price):
   In a single batched call across USD, EUR, GBP, CAD, AUD, JPY, MYR, NGN, and PHP, PebblePay converts any merchant's local-currency bill (such as a €12.50 Paris café order, £18.00 London bookshop receipt, ¥1,800 Tokyo ramen bowl, ₦25,000 Lagos studio invoice, or ₱850 Manila market basket) into the exact micro-USDC raw settlement amount anchored to CoinGecko's live usd-coin peg ($0.999254 at Slot #477,223,741 -> 13.53054 USDC for €12.50).

2. Single-Call Batched On-Chain Liquidity & RWA Pricing (GeckoTerminal v2 GET /networks/solana/tokens/multi/{mints}):
   All 17 Mainnet-verified Solana mints — 10 everyday SPL tokens (USDC, SOL, JUP, BONK, WIF, RAY, PYTH, JTO, RENDER, HNT), 5 live-verified Token-2022 xStock RWAs (GLDx, TSLAx, NVDAx, SPCXx, BRK.Bx), and 2 live guardrail stress tokens (Pixel, ZOTH) — are queried in ONE batched HTTP request for total_reserve_in_usd, volume_usd.h24, and on-chain spot prices, preventing burst HTTP 429 errors. Using CoinGecko /simple/price for canonical major-token pricing protects against spoofed spam pools that can appear in raw top_pools lists on WSOL/USDC.

3. Plain-English Consumer Safety Guardrails (READY / CAUTION / BLOCKED):
   GeckoTerminal liquidity depth ($25K block / $100K caution), order-to-pool share (0.5% / 2.0%), and wash-trade pool integrity (reserve < $1,000 with 24h volume > $50,000) combine with live Jupiter swap math to stop newcomers from burning money on thin or drained pools. In our live Mainnet benchmark (Slot #477,223,741), PebblePay rated all 15 liquid SPL & xStock RWA tokens READY (0.0025%–0.6265% cost vs 5.12% traditional card fees, cutting fees 98.4%–99.0% across 6 global fiat presets), while automatically blocking Pixel ($1,544.52 thin pool) and ZOTH ($0.0083 drained pool reporting $11.99M 24h volume that would lose 99.939% of a €12.50 bill), veiling the QR code and offering a one-click switch to USDC.

4. Zero-Key Reliability & Secret Isolation:
   A 3-tier adapter (Pro -> Demo -> public zero-key) with secret-free ApiTierInfo, bounded 429 Retry-After backoff, TTL caching, and a recorded live Mainnet fallback snapshot ensures judges can run the full app immediately with zero paid keys.
```

### 5. How does your project use Solana?

```text
PebblePay uses live Solana Mainnet infrastructure end-to-end across quoting, atomic swap transaction construction, Solana Pay QR standards, dual-program wallet scanning, and honest dry-run preflight verification:

1. Live Jupiter Lite v1 ExactOut & Calibrated ExactIn Routing:
   Primary quotes call Jupiter Lite v1 (swapMode=ExactOut) locked to the exact raw micro-USDC settlement target so the merchant receives exact USDC regardless of which SPL token the customer spends. For Token-2022 xStock RWAs (GLDx, TSLAx, NVDAx, SPCXx, BRK.Bx) where ExactOut routes are unavailable, PebblePay automatically runs calibrated ExactIn_fallback quoting so merchants are never underpaid.

2. Real Unsigned Solana Pay Transaction Requests (Atomic Swap-to-Merchant-USDC & Direct USDC + SPL Memo):
   Every invoice generates a deterministic 32-byte Base58 Solana Pay reference key, a standard Solana Pay Transfer URI, a spec-compliant Transaction Request endpoint (GET/POST /api/solana-pay/{invoice_id}), and crisp vector SVG QR codes built with a pure-Python ISO/IEC 18004 V1–V16 ECC-M Reed-Solomon encoder (zero external QR deps). When a wallet (Phantom, Solflare, Backpack) POSTs its public key to /api/solana-pay/{invoice_id}, PebblePay returns a real unsigned transaction: either a live Jupiter v6 (JUP6Lkb...) atomic swap with destinationTokenAccount set directly to the merchant's live USDC Associated Token Account, or a pure-Python legacy wire transaction pairing SPL Token TransferChecked (USDC) with SPL Memo v2 carrying PebblePay:<invoice_id>.

3. Live Solana Mainnet RPC Verification, SPL + Token-2022 Wallet Scanner & Honest Dry-Run Simulation:
   - All 17/17 catalog mints are verified live on Solana Mainnet via batched getMultipleAccounts (jsonParsed) and getSlot (Slot #477,223,741).
   - "Check My Wallet" (GET /api/wallet/{address}/pay-options) scans live Mainnet getBalance plus getTokenAccountsByOwner across BOTH SPL Token (Tokenkeg...) and Token-2022 (TokenzQd...) programs, ranking the cheapest safe tokens a user already holds (reserving a 0.005 SOL rent/fee buffer).
   - "Verify on Solana Mainnet (Dry-Run)" (POST /api/invoices/{id}/simulate) submits the real unsigned transaction to live Mainnet simulateTransaction (strictly dry-run; zero real funds moved). In our live capture targeting merchant USDC ATA 9SHQTA66Ekh7ZgMnKWsjxXk6DwXku8przs45E8bcEe38, 6/6 funded everyday tokens passed with err=null at 5,000 lamports ($0.000344): USDC (22,270 CU), SOL (72,158 CU), JUP (112,969 CU), BONK (121,421 CU), WIF (178,472 CU), and RAY (144,708 CU); GLDx built a real 541-byte unsigned Jupiter v6 swap and honestly reported unsigned_swap_built_payer_balance_needed (Custom 6025) because the public demo payer holds zero GLDx; and ZOTH was stopped pre-simulation as blocked_by_guardrail (0 CU).
```

### 6. Team members' X handles

```text
[X_HANDLE] (BA Clark)
```

### 7. Any feedback on building with Coingecko API?

```text
Building PebblePay live against CoinGecko v3 and GeckoTerminal v2 surfaced four concrete improvements that would make Consumer Apps on Solana even faster and safer:

1. Filter spoofed spam pools out of GeckoTerminal `top_pools` for canonical majors (WSOL / USDC):
   During live Solana Mainnet queries with `include=top_pools`, low-legitimacy or spoofed pools occasionally ranked inside `top_pools` for WSOL and USDC. We worked around this by anchoring major-token FX/spot pricing to CoinGecko `/simple/price` and using token-level `total_reserve_in_usd` from GeckoTerminal `/networks/solana/tokens/multi/{mints}`. Adding a `verified_pools_only=true` filter or minimum-reserve floor on `top_pools` would save every consumer payment app from implementing custom canonical-price guards.

2. Unified multi-fiat FX + Solana multi-mint endpoint for checkout apps:
   Multi-currency consumer checkout currently requires combining CoinGecko `/simple/price` (for local fiat FX across EUR, GBP, JPY, NGN, PHP, etc.) with GeckoTerminal `/networks/solana/tokens/multi/{mints}` (for on-chain Token-2022 RWAs and long-tail SPL reserves). A single optional `vs_currencies` parameter on `/onchain/networks/solana/tokens/multi` (or returning fiat FX alongside on-chain reserves) would cut cold-start checkout latency in half and simplify caching.

3. Explicit pool-integrity / wash-trade anomaly flags on `/tokens/multi`:
   In our live Mainnet capture, `ZOTH` (`J1LWmqu9RAYFoHUoVWvnagK2nqfA9HDXxqP8XuThXGLT`) reported $11.99M in 24h DEX volume on just $0.0083 of actual pool liquidity — a classic drained-pool trap that loses 99.94% of a customer's payment if unguarded. Exposing a first-class boolean risk flag (e.g., `low_liquidity_high_volume_anomaly` or `effective_exit_liquidity_usd`) directly in `/tokens/multi` would help consumer wallets and checkout flows block toxic tokens consistently without re-deriving heuristics.

4. Standardized rate-limit quota headers across CoinGecko v3 and GeckoTerminal v2:
   Returning consistent `X-RateLimit-Remaining`, `X-RateLimit-Reset`, and numeric `Retry-After` headers across both public/demo CoinGecko v3 and GeckoTerminal v2 endpoints would allow consumer backends to dynamically tune TTL cache lifetimes instead of relying on defensive static backoff timers.
```

---

## Five-Criterion Judge Rubric Mapping

Direct mapping to the Consumer Apps track rubric and explicit lens — *"Could someone new to crypto use it without help?"*:

| Judging Criterion | How PebblePay Delivers | Verifiable Evidence in Repo |
| :--- | :--- | :--- |
| **1. Usefulness** *(Real problem for a specific user; usable next week)* | Solves the real friction of everyday crypto payments: merchants think in `EUR`/`GBP`/`JPY`/`NGN`/`PHP`/`USD` and want exact `USDC` without volatility, while customers hold mixed SPL tokens or tokenized gold/stocks (`GLDx`, `NVDAx`) and fear overpaying or getting rekt on illiquid pools. Cuts traditional `2.9% + $0.30` card fees by **`98.4%–99.0%`** across all 6 global merchant presets. | [README.md](../README.md), [pebblepay-benchmark.json](evidence/pebblepay-benchmark.json), [multifiat_solana_pay_comparison.png](evidence/multifiat_solana_pay_comparison.png) |
| **2. CoinGecko Data at Work** *(Deep, accurate data driving the product)* | Drives all 3 user-facing pillars: live 9-currency FX anchored to `usd-coin`, single-batch GeckoTerminal `total_reserve_in_usd` & `volume_usd.h24` across all 17 verified mints (avoiding burst 429s and WSOL/USDC spam pools), and a 5-check guardrail that catches real drained-pool traps (`ZOTH` `$0.0083` reserve / `99.939%` loss) and thin pools (`Pixel` `$1,544.52`). Zero keys needed out of the box, 3-tier Pro/Demo/Public ready. | [src/pebblepay/pricing_engine.py](../src/pebblepay/pricing_engine.py), [src/pebblepay/checkout_router.py](../src/pebblepay/checkout_router.py), [consumer_checkout_cost_and_guardrails.png](evidence/consumer_checkout_cost_and_guardrails.png) |
| **3. Execution** *(Works end-to-end directly from README.md)* | Single-command install (`pip install -e ".[dev]"` -> `pebblepay-server` on `:8088`) works zero-key immediately. Backed by **`31/31` passing offline tests** (`pytest tests/test_pebblepay.py -q`), `0`-error Playwright `1920x1080` visual QA across 5 states, clean `pip install --dry-run -e .`, strict Base58 and path-traversal hardening, and zero fabricated simulation outputs. | [tests/test_pebblepay.py](../tests/test_pebblepay.py), [benchmarks/run_checkout_benchmark.py](../benchmarks/run_checkout_benchmark.py), [docs/architecture.md](architecture.md) |
| **4. Solana Integration** *(Meaningful on-chain data, wallets, payments, programs)* | Live Jupiter Lite v1 `ExactOut` + calibrated `ExactIn_fallback` for Token-2022 RWAs; live `POST /swap/v1/swap` with `destinationTokenAccount = merchant_usdc_ata` (Jupiter v6 atomic swap); pure-Python legacy `SPL TransferChecked + SPL Memo v2` serializer; spec-compliant Solana Pay Transfer URIs & Transaction Request API (`/api/solana-pay/{id}`) with pure-Python ISO V1–V16 SVG QR codes; live Mainnet `getMultipleAccounts` (`17/17`), dual SPL + Token-2022 wallet scanner, and **`6/6` passing live Mainnet `simulateTransaction` dry-runs** (`USDC/SOL/JUP/BONK/WIF/RAY`) plus honest `GLDx` `541 B` tx build and `ZOTH` `0 CU` block. | [src/pebblepay/solana_pay.py](../src/pebblepay/solana_pay.py), [src/pebblepay/qr_svg.py](../src/pebblepay/qr_svg.py), [src/pebblepay/api.py](../src/pebblepay/api.py) |
| **5. Design & Demo** *(Newcomer-friendly UX & clear `< 3:00` video story)* | Warm Porcelain light-first fintech design (+ dark mode toggle) with just **2 clean modes** (*Pay Checkout* & *Create a Bill*), zero crypto jargon on the main card, plain-English Green/Amber/Red verdict banner, 1-click *Switch to save* recovery, QR safety veil on blocked tokens, and progressive-disclosure transparency drawer for power users. Accompanied by 5 crisp `1920x1080` screenshots, 2 `1600x900` editorial charts, and a `< 3:00` narrated walkthrough video. | [web/index.html](../web/index.html), [demo/screenshots/](../demo/screenshots/01-checkout-ready-light.png), [demo/demo-video.mp4](../demo/demo-video.mp4) |

---

**[Data provided by CoinGecko](https://www.coingecko.com/en/api)** | **[On-chain data provided by GeckoTerminal](https://www.geckoterminal.com)**
