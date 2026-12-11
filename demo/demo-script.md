# PebblePay Demo Video Script & Production Sheet

## Production Specifications
- **Exact Runtime**: `159.19s` (02:39 — strictly under the 3:00 / 175.0s Superteam Earn limit)
- **Video Stream**: `1920x1080`, `30 fps`, H.264 (`libx264`, `yuv420p`, `CRF 20`, `+faststart`)
- **Audio Stream**: `AAC 48 kHz`, `192 kbps`, stereo, 2-pass EBU R128 `loudnorm` (`-14 LUFS`, `TP -1.5 dBTP`, `LRA 11`)
- **Voiceover**: Edge-TTS `en-US-AndrewNeural` (`+4%` rate)
- **Visual Identity**: Light-First Warm Consumer Fintech (Warm Porcelain `#F7F5F0`, Pure White `#FFFFFF`, Botanical Emerald Teal `#0D9488`, Deep Charcoal Ink `#111827`, Coral Alert `#BE123C`) with animated emerald progress rail and persistent bottom attribution bar on every frame.
- **Deliverables**: `demo/demo-video.mp4`, `demo/demo-video.srt`, `demo/demo-script.md`

## Honesty & Attribution Commitment
- PebblePay builds real unsigned Jupiter v6 atomic swap-to-USDC Solana Pay transactions targeting the merchant's USDC Associated Token Account (`9SHQTA66Ekh7ZgMnKWsjxXk6DwXku8przs45E8bcEe38`).
- All live Solana Mainnet verification proofs use read-only `simulateTransaction` dry-runs moving **zero real funds**; `GLDx` honestly reports its `541-byte` unsigned swap transaction built while noting the demo payer wallet does not hold GLDx on-chain.
- Persistent on-screen attribution across all frames: `Data provided by CoinGecko (coingecko.com/en/api) | On-chain data provided by GeckoTerminal (geckoterminal.com)`.

## 9-Scene Shotlist & Narration

### Scene 1: Title Card: Pay With Any Solana Token (`00:00 - 00:13` | `13.21s`)
- **Visual Asset**: Custom 1080p Warm Porcelain Title Card (`01_title.png`)
- **Narration**:
  - `00:00 - 00:13`: "Meet PebblePay: pay any local bill with any Solana token. Built for one consumer question — could someone new to crypto use it without help? Merchants price in nine everyday currencies, settling exact USDC up to ninety-nine percent cheaper than credit cards."

### Scene 2: Live Consumer Checkout (Light Mode — Café Lumi Paris) (`00:13 - 00:36` | `22.30s`)
- **Visual Asset**: `demo/screenshots/01-checkout-ready-light.png`
- **Narration**:
  - `00:13 - 00:27`: "At Cafe Lumi in Paris, twelve euros fifty converts via live CoinGecko FX into exact thirteen dollars fifty-three USDC. Spending SOL shows green Ready to Pay: zero point one nine nine two SOL at zero point zero one percent extra cost."
  - `00:28 - 00:35`: "Solana fees stay under a tenth of a cent, saving sixty-four cents versus a credit card, with a scannable pure-SVG Solana Pay QR code."

### Scene 3: Live Solana Mainnet Dry-Run & Transparency Drawer (`00:36 - 00:54` | `18.66s`)
- **Visual Asset**: `demo/screenshots/04-mainnet-verified-route-light.png`
- **Narration**:
  - `00:36 - 00:45`: "Verify on Solana Mainnet dry-runs the real unsigned Jupiter v6 atomic swap-to-USDC transaction: verified at seventy-two thousand compute units, moving zero real funds."
  - `00:45 - 00:54`: "The route and safety drawer shows five of five green checks, Raydium CLMM ExactOut routing, a half-percent slippage ceiling, and the merchant's USDC token account."

### Scene 4: Active Consumer Guardrail — Blocking Drained Pool ZOTH (`00:54 - 01:12` | `18.23s`)
- **Visual Asset**: `demo/screenshots/02-guardrail-blocked-light.png`
- **Narration**:
  - `00:54 - 01:02`: "On live drained pool Zoth — under one cent of GeckoTerminal reserve versus twelve million in wash volume — PebblePay flips red: Blocked, Unsafe to Spend."
  - `01:02 - 01:12`: "It veils the QR code as Paused for safety, reveals the merchant would get just one cent — a ninety-nine point nine percent loss — and offers one-click Switch to USDC saving twelve euros forty-nine."

### Scene 5: Mainnet Benchmark: 17 Live Tokens & Guardrail Safety Map (`01:12 - 01:33` | `21.02s`)
- **Visual Asset**: `docs/evidence/consumer_checkout_cost_and_guardrails.png`
- **Narration**:
  - `01:13 - 01:26`: "Across seventeen Mainnet-verified tokens — ten everyday SPL tokens, five Token-2022 xStock RWAs, and two traps — all fifteen safe tokens settle between zero point zero zero three and zero point six three percent."
  - `01:26 - 01:33`: "Far below the five point one two percent traditional card fee, while the red guardrail zone cleanly blocks thin-pool Pixel and drained Zoth."

### Scene 6: Dark Mode & Token-2022 Gold xStock (GLDx) Checkout (`01:33 - 01:49` | `15.11s`)
- **Visual Asset**: `demo/screenshots/05-checkout-dark.png`
- **Narration**:
  - `01:34 - 01:48`: "PebblePay also features Dark Mode and Token-2022 real-world assets. Pay a twelve euro fifty bill with zero point zero four Gold xStock — alongside Tesla, Nvidia, SpaceX, and Berkshire xStocks — with a white QR frame that stays scannable."

### Scene 7: Merchant POS Cashier (Create a Bill — 9 Currencies) (`01:49 - 02:04` | `15.18s`)
- **Visual Asset**: `demo/screenshots/03-merchant-pos-light.png`
- **Narration**:
  - `01:49 - 02:03`: "Create a Bill turns PebblePay into a Merchant POS cashier with nine custom currency pills and zero native dropdowns. Harbor Coffee Roasters enters eighteen pounds — exact twenty-three dollars thirty-five USDC via CoinGecko FX — generating a link and QR in seconds."

### Scene 8: Global 6-Currency Savings & Mainnet Simulation Proofs (`02:04 - 02:25` | `20.94s`)
- **Visual Asset**: `docs/evidence/multifiat_solana_pay_comparison.png`
- **Narration**:
  - `02:04 - 02:13`: "Across Paris, London, Tokyo, Lagos, Manila, and New York, PebblePay cuts merchant checkout fees ninety-eight point four to ninety-nine percent versus cards."
  - `02:13 - 02:24`: "Six of six live Solana Mainnet dry-runs pass moving zero funds — from USDC to WIF and Raydium — while Gold xStock honestly reports an unsigned swap built awaiting balance, and Zoth stays blocked at zero."

### Scene 9: Closing Card: Zero-Key Reproducible & Attribution (`02:25 - 02:39` | `14.54s`)
- **Visual Asset**: Custom 1080p Warm Porcelain Closing Card (`09_closing.png`)
- **Narration**:
  - `02:25 - 02:38`: "PebblePay is MIT open-source and zero-key reproducible today: pip install, run thirty-one passing pytest checks, and start pebblepay-server on port eight zero eight eight. Data provided by CoinGecko, with on-chain data provided by GeckoTerminal."

## Data Attribution
- **Data provided by CoinGecko**: `https://www.coingecko.com/en/api`
- **On-chain data provided by GeckoTerminal**: `https://www.geckoterminal.com`
