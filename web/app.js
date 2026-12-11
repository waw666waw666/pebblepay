'use strict';

(function () {
  /* ========================================================================
     Constants & Safe Inline SVG Icons (Zero Emojis, Zero External Assets)
     ======================================================================== */

  const ICON_CHECK_CIRCLE =
    '<svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="10" cy="10" r="7.5"/><path d="m6.8 10.2 2.2 2.2 4.4-4.6"/></svg>';

  const ICON_ALERT_TRIANGLE =
    '<svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 3.2 17.2 16H2.8L10 3.2Z"/><path d="M10 8.2v3.6M10 14h.01"/></svg>';

  const ICON_SHIELD_BLOCK =
    '<svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 2.6 16.5 5v4.6c0 4.1-2.8 6.9-6.5 8.1-3.7-1.2-6.5-4-6.5-8.1V5L10 2.6Z"/><path d="M7.5 7.5 12.5 12.5M12.5 7.5 7.5 12.5"/></svg>';

  const ICON_CHECK_SM =
    '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m3.5 8.3 2.8 2.8L12.5 5"/></svg>';

  const ICON_X_SM =
    '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 4.5 11.5 11.5M11.5 4.5 4.5 11.5"/></svg>';

  const BASE58_RE = /^[1-9A-HJ-NP-Za-km-z]{32,48}$/;

  const ZERO_DECIMAL_CURRENCIES = new Set(['JPY']);

  /* ========================================================================
     Application State
     ======================================================================== */

  const state = {
    mode: 'checkout',
    catalog: null,
    currencyMap: new Map(),
    tokenBySymbol: new Map(),
    tokenByMint: new Map(),

    // Mode 1: Active customer checkout bill
    activePresetId: null,
    isCustomBill: false,
    bill: {
      merchant_name: 'Cafe Lumi Paris',
      item_label: '2x Oat Flat White & Croissant',
      currency: 'EUR',
      amount: 12.5,
      merchant_wallet: '',
      merchant_usdc_ata: '',
    },
    activeCategory: 'everyday',
    selectedTokenKey: 'SOL',
    isCustomMintActive: false,
    checkoutQrMode: 'tx_request',
    qrVeilDismissedKey: null,

    // Active API results for Mode 1
    activeQuote: null,
    activeInvoice: null,
    activeSimulation: null,
    quoteSeq: 0,
    quoteController: null,
    invoiceController: null,

    // Active Wallet Lookup
    activeWalletAddress: '',
    walletScan: null,
    walletOptionMap: new Map(),

    // Mode 2: Merchant POS Builder
    builderCurrency: 'EUR',
    builderQrMode: 'tx_request',
    builderInvoice: null,
    builderInitialized: false,
  };

  /* ========================================================================
     DOM References
     ======================================================================== */

  const dom = {};

  function cacheDom() {
    const ids = [
      'tab-checkout',
      'tab-builder',
      'view-checkout',
      'view-builder',
      'live-status-pill',
      'header-fx-status',
      'header-slot-status',
      'theme-toggle-btn',
      'header-share-btn',
      'header-share-label',

      // Mode 1 Left
      'preset-strip',
      'bill-merchant-name',
      'custom-bill-tag',
      'bill-item-label',
      'bill-fiat-amount',
      'bill-usdc-line',
      'category-tabs',
      'open-wallet-btn',
      'wallet-btn-label',
      'wallet-active-bar',
      'wallet-active-text',
      'wallet-reopen-btn',
      'wallet-clear-btn',
      'custom-token-bar',
      'custom-token-label',
      'custom-token-clear-btn',
      'token-grid',
      'custom-mint-form',
      'custom-mint-input',
      'custom-mint-submit',

      // Mode 1 Right
      'guardrail-banner',
      'guardrail-icon',
      'guardrail-badge',
      'quote-source-tag',
      'guardrail-headline',
      'guardrail-explanation',
      'switch-save-btn',
      'switch-save-label',
      'receipt-you-pay',
      'receipt-extra-cost',
      'receipt-network-fee',
      'receipt-card-savings',
      'receipt-merchant-usdc',
      'receipt-settlement-note',
      'compare-grid',
      'checkout-qr-box',
      'qr-blocked-veil',
      'qr-veil-switch-btn',
      'qr-veil-reveal-btn',
      'qr-mode-tx',
      'qr-mode-transfer',
      'copy-checkout-uri-btn',
      'copy-checkout-uri-label',
      'verify-mainnet-btn',
      'verify-mainnet-label',
      'verify-idle-state',
      'verify-live-state',
      'sim-status-badge',
      'sim-slot',
      'sim-program',
      'sim-units',
      'sim-fee',
      'sim-honesty-note',
      'math-drawer-trigger',
      'math-drawer-preview',

      // Mode 2 Builder
      'builder-form',
      'builder-currency-grid',
      'builder-currency-symbol',
      'builder-amount',
      'builder-sample-btn',
      'builder-usdc-preview',
      'builder-merchant-name',
      'builder-item-label',
      'builder-wallet',
      'builder-error-msg',
      'builder-generate-btn',
      'builder-generate-label',
      'preview-merchant-name',
      'preview-item-label',
      'preview-fiat-amount',
      'preview-usdc-amount',
      'builder-qr-box',
      'builder-qr-tx',
      'builder-qr-transfer',
      'preview-invoice-id',
      'preview-merchant-ata',
      'preview-fx-rate',
      'builder-share-url',
      'builder-copy-link-btn',
      'preview-as-customer-btn',
      'builder-copy-uri-btn',

      // Overlays & Toast
      'wallet-modal',
      'close-wallet-modal',
      'wallet-lookup-form',
      'wallet-address-input',
      'wallet-scan-submit',
      'demo-wallets-list',
      'wallet-results-empty',
      'wallet-results-list',
      'math-drawer',
      'close-math-drawer',
      'drawer-checks-list',
      'drawer-quote-kv',
      'drawer-route-hops',
      'drawer-settlement-kv',
      'drawer-sim-summary',
      'toast-region',
    ];
    for (const id of ids) {
      dom[id] = document.getElementById(id);
    }
  }

  /* ========================================================================
     Formatting & Security Helpers
     ======================================================================== */

  function getCurrencyInfo(code) {
    const upper = String(code || 'USD').toUpperCase();
    return (
      state.currencyMap.get(upper) || {
        code: upper,
        symbol: upper === 'EUR' ? '\u20AC' : upper === 'GBP' ? '\u00A3' : '$',
        name: upper,
        usd_per_unit: 1,
        units_per_usd: 1,
        sample_amount: 15,
      }
    );
  }

  function formatNumber(value, minDec, maxDec) {
    const num = Number(value);
    if (!Number.isFinite(num)) return '--';
    return num.toLocaleString('en-US', {
      minimumFractionDigits: minDec,
      maximumFractionDigits: maxDec,
    });
  }

  function formatFiat(amount, currencyCode, explicitSymbol, compactBill) {
    const num = Number(amount);
    if (!Number.isFinite(num)) return '--';
    const cur = getCurrencyInfo(currencyCode);
    const sym = explicitSymbol || cur.symbol || '$';
    const abs = Math.abs(num);
    const sign = num < 0 ? '-' : '';

    if (compactBill && cur.code === 'NGN' && abs >= 1000 && abs % 1000 === 0) {
      return `${sign}${sym}${Math.round(abs / 1000)}k`;
    }

    let minDec = 2;
    let maxDec = 2;
    if (ZERO_DECIMAL_CURRENCIES.has(cur.code)) {
      minDec = 0;
      maxDec = 0;
    } else if (cur.code === 'NGN' && abs >= 100) {
      minDec = 0;
      maxDec = 0;
    } else if (compactBill && Math.abs(abs - Math.round(abs)) < 1e-6 && abs >= 10) {
      minDec = 0;
      maxDec = 0;
    } else if (abs > 0 && abs < 0.01) {
      minDec = 2;
      maxDec = 4;
    }

    const spaced = sym.length > 2 ? `${sym} ` : sym;
    return `${sign}${spaced}${formatNumber(abs, minDec, maxDec)}`;
  }

  function formatUsdPrice(price) {
    const num = Number(price);
    if (!Number.isFinite(num) || num <= 0) return '--';
    if (num >= 1000) return `$${formatNumber(num, 0, 2)}`;
    if (num >= 1) return `$${formatNumber(num, 2, 2)}`;
    if (num >= 0.01) return `$${formatNumber(num, 3, 4)}`;
    if (num >= 0.0001) return `$${num.toFixed(5)}`;
    return `$${num.toFixed(7)}`;
  }

  function formatTokenAmount(amount, symbol) {
    const num = Number(amount);
    if (!Number.isFinite(num)) return '--';
    const upper = String(symbol || '').toUpperCase();
    if (upper === 'USDC' || upper === 'USDT') {
      return formatNumber(num, 2, 2);
    }
    if (num >= 10000) return formatNumber(num, 0, 0);
    if (num >= 100) return formatNumber(num, 0, 2);
    if (num >= 1) return formatNumber(num, 2, 4);
    if (num >= 0.01) return formatNumber(num, 4, 4);
    if (num >= 0.0001) return formatNumber(num, 5, 6);
    if (num === 0) return '0';
    return num.toPrecision(4);
  }

  function formatCompactUsd(amount) {
    const num = Number(amount);
    if (!Number.isFinite(num) || num <= 0) return '$0';
    if (num >= 1e9) return `$${(num / 1e9).toFixed(1)}B`;
    if (num >= 1e6) return `$${(num / 1e6).toFixed(1)}M`;
    if (num >= 1e3) return `$${(num / 1e3).toFixed(0)}K`;
    return `$${Math.round(num)}`;
  }

  function shortenAddress(addr, head, tail) {
    const s = String(addr || '').trim();
    if (!s) return '--';
    const h = head || 5;
    const t = tail || 4;
    if (s.length <= h + t + 3) return s;
    return `${s.slice(0, h)}...${s.slice(-t)}`;
  }

  function getPresetShortCity(preset) {
    const id = String(preset.id || '').toLowerCase();
    const name = String(preset.merchant_name || '');
    if (id.includes('paris') || name.toLowerCase().includes('paris')) return 'Paris';
    if (id.includes('london') || name.toLowerCase().includes('london')) return 'London';
    if (id.includes('tokyo') || name.toLowerCase().includes('tokyo')) return 'Tokyo';
    if (id.includes('lagos') || name.toLowerCase().includes('lagos')) return 'Lagos';
    if (id.includes('manila') || name.toLowerCase().includes('manila')) return 'Manila';
    if (id.includes('nyc') || id.includes('new_york') || name.toLowerCase().includes('nyc')) return 'NYC';
    return name.split(/\s+/)[0] || preset.currency;
  }

  function getLiquidityBadge(reserveUsd, category) {
    const r = Number(reserveUsd);
    if (category === 'guardrail_demo' || (Number.isFinite(r) && r < 10000)) {
      return { cls: 'liq-thin', label: 'Thin pool' };
    }
    if (!Number.isFinite(r) || r < 50000) {
      return { cls: 'liq-warn', label: 'Moderate pool' };
    }
    if (r >= 500000) {
      return { cls: 'liq-deep', label: 'Deep liquidity' };
    }
    return { cls: 'liq-deep', label: 'Good liquidity' };
  }

  function renderSafeQr(container, svgMarkup) {
    if (!container) return;
    container.textContent = '';
    if (!svgMarkup || typeof svgMarkup !== 'string') {
      const ph = document.createElement('div');
      ph.className = 'qr-placeholder';
      ph.textContent = 'QR unavailable';
      container.appendChild(ph);
      return;
    }

    const trimmed = svgMarkup.trim();
    if (trimmed.startsWith('data:image/')) {
      const img = document.createElement('img');
      img.src = trimmed;
      img.alt = 'Solana Pay QR code';
      container.appendChild(img);
      return;
    }

    try {
      const parser = new DOMParser();
      const doc = parser.parseFromString(trimmed, 'image/svg+xml');
      const root = doc.documentElement;
      if (!root || root.tagName.toLowerCase() !== 'svg') {
        throw new Error('Invalid SVG');
      }
      root.querySelectorAll('script, foreignObject').forEach((el) => el.remove());
      root.setAttribute('width', '100%');
      root.setAttribute('height', '100%');
      root.setAttribute('shape-rendering', 'crispEdges');
      root.setAttribute('role', 'img');
      root.setAttribute('aria-label', 'Scannable Solana Pay QR code');
      container.appendChild(document.importNode(root, true));
    } catch (_err) {
      const ph = document.createElement('div');
      ph.className = 'qr-placeholder';
      ph.textContent = 'QR render error';
      container.appendChild(ph);
    }
  }

  async function copyToClipboard(text, buttonLabelEl, originalLabel, toastMsg) {
    if (!text) {
      showToast('Nothing ready to copy yet.', true);
      return;
    }
    let ok = false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        ok = true;
      }
    } catch (_err) {
      ok = false;
    }

    if (!ok) {
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.left = '-9999px';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        ok = document.execCommand('copy');
        document.body.removeChild(ta);
      } catch (_err) {
        ok = false;
      }
    }

    if (ok) {
      showToast(toastMsg || 'Copied to clipboard');
      if (buttonLabelEl && originalLabel) {
        buttonLabelEl.textContent = 'Copied';
        window.setTimeout(() => {
          buttonLabelEl.textContent = originalLabel;
        }, 1700);
      }
    } else {
      showToast('Could not access clipboard.', true);
    }
  }

  function showToast(message, isError) {
    if (!dom['toast-region']) return;
    const item = document.createElement('div');
    item.className = isError ? 'toast-item is-error' : 'toast-item';
    item.textContent = message;
    dom['toast-region'].appendChild(item);
    window.setTimeout(() => {
      item.remove();
    }, 2600);
  }

  async function fetchJson(url, options) {
    const resp = await fetch(url, options);
    let payload = null;
    try {
      payload = await resp.json();
    } catch (_err) {
      payload = null;
    }
    if (!resp.ok) {
      const detail =
        (payload && (payload.detail || payload.message || payload.error)) ||
        `Request failed (${resp.status})`;
      const msg = typeof detail === 'string' ? detail : JSON.stringify(detail);
      throw new Error(msg);
    }
    return payload;
  }

  /* ========================================================================
     Theme & Mode Navigation
     ======================================================================== */

  function toggleTheme() {
    const html = document.documentElement;
    const current = html.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
    const next = current === 'dark' ? 'light' : 'dark';
    html.setAttribute('data-theme', next);
    try {
      localStorage.setItem('pebblepay-theme', next);
    } catch (_err) {}
  }

  function setMode(mode) {
    state.mode = mode === 'builder' ? 'builder' : 'checkout';
    const isCheckout = state.mode === 'checkout';

    dom['tab-checkout'].classList.toggle('is-active', isCheckout);
    dom['tab-checkout'].setAttribute('aria-selected', String(isCheckout));
    dom['tab-builder'].classList.toggle('is-active', !isCheckout);
    dom['tab-builder'].setAttribute('aria-selected', String(!isCheckout));

    dom['view-checkout'].classList.toggle('is-hidden', !isCheckout);
    dom['view-builder'].classList.toggle('is-hidden', isCheckout);

    if (!isCheckout && !state.builderInitialized && state.catalog) {
      state.builderInitialized = true;
      generateBuilderInvoice(true);
    }
  }

  /* ========================================================================
     Overlays (Wallet Modal & Math Drawer — Smooth, Esc & Backdrop Close)
     ======================================================================== */

  function openWalletModal() {
    closeMathDrawer();
    dom['wallet-modal'].classList.add('is-open');
    dom['wallet-modal'].setAttribute('aria-hidden', 'false');
    if (dom['wallet-address-input']) {
      window.setTimeout(() => dom['wallet-address-input'].focus(), 60);
    }
  }

  function closeWalletModal() {
    dom['wallet-modal'].classList.remove('is-open');
    dom['wallet-modal'].setAttribute('aria-hidden', 'true');
  }

  function openMathDrawer() {
    closeWalletModal();
    dom['math-drawer'].classList.add('is-open');
    dom['math-drawer'].setAttribute('aria-hidden', 'false');
    dom['math-drawer-trigger'].setAttribute('aria-expanded', 'true');
  }

  function closeMathDrawer() {
    dom['math-drawer'].classList.remove('is-open');
    dom['math-drawer'].setAttribute('aria-hidden', 'true');
    dom['math-drawer-trigger'].setAttribute('aria-expanded', 'false');
  }

  /* ========================================================================
     Catalog Loading & Initial Rendering
     ======================================================================== */

  async function loadCatalog() {
    const data = await fetchJson('/api/catalog');
    state.catalog = data;

    state.currencyMap.clear();
    for (const c of data.currencies || []) {
      state.currencyMap.set(String(c.code).toUpperCase(), c);
    }

    state.tokenBySymbol.clear();
    state.tokenByMint.clear();
    for (const t of data.tokens || []) {
      if (t.symbol) state.tokenBySymbol.set(String(t.symbol).toUpperCase(), t);
      if (t.mint) state.tokenByMint.set(String(t.mint), t);
    }

    updateHeaderStatus(data);
    renderPresets(data.presets || []);
    renderBuilderCurrencies(data.currencies || []);
    renderDemoWallets(data.demo_wallets || []);

    // Default merchant receiving wallet for Mode 2
    const firstPreset = (data.presets || [])[0];
    if (firstPreset && firstPreset.merchant_wallet && !dom['builder-wallet'].value) {
      dom['builder-wallet'].value = firstPreset.merchant_wallet;
    }
    updateBuilderFxPreview();

    // Check URL query params for shared checkout links
    const params = new URLSearchParams(window.location.search);
    const sharedInvoiceId = params.get('invoice');
    const sharedCurrency = params.get('currency');
    const sharedAmount = parseFloat(params.get('amount') || '');

    if (sharedInvoiceId) {
      const loaded = await tryLoadSharedInvoice(sharedInvoiceId);
      if (loaded) {
        renderTokenGrid();
        return;
      }
    }

    if (sharedCurrency && Number.isFinite(sharedAmount) && sharedAmount > 0) {
      const curUpper = sharedCurrency.toUpperCase();
      state.activePresetId = null;
      state.isCustomBill = true;
      state.bill = {
        merchant_name: params.get('merchant') || 'Custom Merchant Bill',
        item_label: params.get('item') || 'Solana Pay Checkout',
        currency: state.currencyMap.has(curUpper) ? curUpper : 'USD',
        amount: sharedAmount,
        merchant_wallet:
          params.get('wallet') || (firstPreset ? firstPreset.merchant_wallet : ''),
        merchant_usdc_ata: firstPreset ? firstPreset.merchant_usdc_ata : '',
      };
      const paramToken = params.get('token');
      state.selectedTokenKey = paramToken || (state.tokenBySymbol.has('SOL') ? 'SOL' : 'USDC');
      syncCategoryForToken(state.selectedTokenKey);
      renderBillHeader();
      renderPresetActiveState();
      renderTokenGrid();
      await refreshCheckoutQuoteAndInvoice();
      return;
    }

    // Default startup: Select first preset (Paris €12.50) + SOL for instant rich quote
    if (firstPreset) {
      selectPreset(firstPreset, true);
    }
    state.selectedTokenKey = state.tokenBySymbol.has('SOL')
      ? 'SOL'
      : ((data.tokens || [])[0] && data.tokens[0].symbol) || 'USDC';
    syncCategoryForToken(state.selectedTokenKey);
    renderTokenGrid();
    await refreshCheckoutQuoteAndInvoice();
  }

  async function tryLoadSharedInvoice(invoiceId) {
    try {
      const inv = await fetchJson(`/api/invoices/${encodeURIComponent(invoiceId)}`);
      if (!inv || !inv.invoice_id) return false;
      const qs = inv.quote_summary || {};
      const cur = (qs.currency || 'USD').toUpperCase();
      const amt = Number(qs.amount || qs.fiat_amount || 10);
      state.activePresetId = null;
      state.isCustomBill = true;
      state.bill = {
        merchant_name: inv.merchant_name || 'Merchant Bill',
        item_label: inv.item_label || 'Solana Pay Checkout',
        currency: state.currencyMap.has(cur) ? cur : 'USD',
        amount: Number.isFinite(amt) && amt > 0 ? amt : 10,
        merchant_wallet: inv.merchant_wallet || '',
        merchant_usdc_ata: inv.merchant_usdc_ata || '',
      };
      state.selectedTokenKey =
        qs.token_symbol || (state.tokenBySymbol.has('SOL') ? 'SOL' : 'USDC');
      syncCategoryForToken(state.selectedTokenKey);
      renderBillHeader();
      renderPresetActiveState();
      await refreshCheckoutQuoteAndInvoice();
      return true;
    } catch (_err) {
      return false;
    }
  }

  function updateHeaderStatus(catalog) {
    const slotNum = Number(catalog.solana_slot);
    if (Number.isFinite(slotNum) && slotNum > 0) {
      dom['header-slot-status'].textContent = `Slot ${slotNum.toLocaleString('en-US')}`;
    } else {
      dom['header-slot-status'].textContent = 'Solana Mainnet';
    }

    let tierText = 'CoinGecko Live FX';
    const tier = catalog.api_tier;
    if (typeof tier === 'string' && tier.toLowerCase().includes('pro')) {
      tierText = 'CoinGecko Pro FX';
    } else if (tier && typeof tier === 'object') {
      const name = String(tier.label || tier.tier || '').toLowerCase();
      if (name.includes('pro')) tierText = 'CoinGecko Pro FX';
      else if (name.includes('demo')) tierText = 'CoinGecko Demo FX';
      else if (name.includes('snapshot') || name.includes('fallback')) {
        tierText = 'CoinGecko FX (Cached)';
      }
    }
    dom['header-fx-status'].textContent = tierText;
  }

  function renderPresets(presets) {
    const strip = dom['preset-strip'];
    strip.textContent = '';

    for (const preset of presets) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'preset-pill';
      btn.dataset.presetId = preset.id;

      const city = document.createElement('span');
      city.className = 'preset-city';
      city.textContent = getPresetShortCity(preset);

      const price = document.createElement('span');
      price.className = 'preset-price tabular';
      price.textContent = formatFiat(preset.amount, preset.currency, null, true);

      btn.appendChild(city);
      btn.appendChild(price);
      btn.addEventListener('click', () => {
        selectPreset(preset, false);
      });
      strip.appendChild(btn);
    }
  }

  function renderPresetActiveState() {
    const pills = dom['preset-strip'].querySelectorAll('.preset-pill');
    pills.forEach((el) => {
      const isActive = !state.isCustomBill && el.dataset.presetId === state.activePresetId;
      el.classList.toggle('is-active', isActive);
    });
  }

  function selectPreset(preset, silent) {
    state.activePresetId = preset.id;
    state.isCustomBill = false;
    state.bill = {
      merchant_name: preset.merchant_name,
      item_label: preset.item_label,
      currency: preset.currency,
      amount: Number(preset.amount),
      merchant_wallet: preset.merchant_wallet || '',
      merchant_usdc_ata: preset.merchant_usdc_ata || '',
    };
    state.qrVeilDismissedKey = null;

    renderBillHeader();
    renderPresetActiveState();

    if (!silent) {
      refreshCheckoutQuoteAndInvoice();
      if (state.activeWalletAddress) {
        scanWalletAddress(state.activeWalletAddress, true);
      }
    }
  }

  function renderBillHeader() {
    dom['bill-merchant-name'].textContent = state.bill.merchant_name;
    dom['bill-item-label'].textContent = state.bill.item_label;
    dom['custom-bill-tag'].classList.toggle('is-hidden', !state.isCustomBill);
    dom['bill-fiat-amount'].textContent = formatFiat(
      state.bill.amount,
      state.bill.currency,
      null,
      false
    );

    const cur = getCurrencyInfo(state.bill.currency);
    const estUsdc = Number(state.bill.amount) * Number(cur.usd_per_unit || 1);
    dom['bill-usdc-line'].textContent = `Merchant settles in exact $${formatNumber(
      estUsdc,
      2,
      2
    )} USDC \u00B7 CoinGecko live FX`;
  }

  /* ========================================================================
     Token Category Tabs & Grid
     ======================================================================== */

  function syncCategoryForToken(tokenKey) {
    const keyUpper = String(tokenKey || '').toUpperCase();
    const token =
      state.tokenBySymbol.get(keyUpper) || state.tokenByMint.get(String(tokenKey || ''));
    if (token && token.category) {
      state.activeCategory = token.category;
      state.isCustomMintActive = false;
      updateCategoryTabUI();
    }
  }

  function updateCategoryTabUI() {
    const tabs = dom['category-tabs'].querySelectorAll('.cat-pill');
    tabs.forEach((btn) => {
      const active = btn.dataset.category === state.activeCategory;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', String(active));
    });
  }

  function renderTokenGrid() {
    const grid = dom['token-grid'];
    grid.textContent = '';

    const tokens = (state.catalog && state.catalog.tokens) || [];
    const filtered = tokens.filter((t) => t.category === state.activeCategory);
    const selectedUpper = String(state.selectedTokenKey || '').toUpperCase();

    if (filtered.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'wallet-results-empty';
      empty.textContent = 'No tokens available in this category.';
      grid.appendChild(empty);
      return;
    }

    for (const token of filtered) {
      const symUpper = String(token.symbol || '').toUpperCase();
      const isSelected =
        !state.isCustomMintActive &&
        (symUpper === selectedUpper || token.mint === state.selectedTokenKey);

      const walletOpt = state.walletOptionMap.get(symUpper) || null;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.role = 'radio';
      btn.setAttribute('aria-checked', String(isSelected));
      btn.className = 'token-tile';
      if (isSelected) btn.classList.add('is-selected');
      if (state.walletScan && walletOpt && !walletOpt.can_cover_bill) {
        btn.classList.add('is-wallet-dim');
      }

      const top = document.createElement('div');
      top.className = 'token-tile-top';

      const symGroup = document.createElement('span');
      symGroup.className = 'token-symbol-group';

      const symEl = document.createElement('span');
      symEl.className = 'token-symbol';
      symEl.textContent = token.symbol;
      symGroup.appendChild(symEl);

      if (token.category === 'rwa') {
        const tag = document.createElement('span');
        tag.className = 'token-tag';
        tag.textContent = 'RWA';
        symGroup.appendChild(tag);
      } else if (token.category === 'guardrail_demo') {
        const tag = document.createElement('span');
        tag.className = 'token-tag';
        tag.textContent = 'Test';
        symGroup.appendChild(tag);
      }

      const priceEl = document.createElement('span');
      priceEl.className = 'token-price tabular';
      priceEl.textContent = formatUsdPrice(token.price_usd);

      top.appendChild(symGroup);
      top.appendChild(priceEl);

      const nameEl = document.createElement('div');
      nameEl.className = 'token-name';
      nameEl.textContent = token.name;

      const bottom = document.createElement('div');
      bottom.className = 'token-tile-bottom';

      const liq = getLiquidityBadge(token.reserve_usd, token.category);
      const liqEl = document.createElement('span');
      liqEl.className = `liq-pill ${liq.cls}`;
      const dot = document.createElement('span');
      dot.className = 'liq-dot';
      const liqText = document.createElement('span');
      liqText.textContent = liq.label;
      liqEl.appendChild(dot);
      liqEl.appendChild(liqText);
      bottom.appendChild(liqEl);

      if (walletOpt) {
        const balChip = document.createElement('span');
        balChip.className = walletOpt.can_cover_bill
          ? 'wallet-bal-chip can-cover'
          : 'wallet-bal-chip low-bal';
        balChip.textContent = walletOpt.can_cover_bill ? 'In wallet' : 'Low bal';
        bottom.appendChild(balChip);
      }

      btn.appendChild(top);
      btn.appendChild(nameEl);
      btn.appendChild(bottom);

      btn.addEventListener('click', () => {
        selectToken(token.symbol, false);
      });

      grid.appendChild(btn);
    }
  }

  function selectToken(tokenKey, isCustomMint) {
    state.selectedTokenKey = tokenKey;
    state.isCustomMintActive = Boolean(isCustomMint);
    state.qrVeilDismissedKey = null;

    if (!state.isCustomMintActive) {
      dom['custom-token-bar'].classList.add('is-hidden');
      syncCategoryForToken(tokenKey);
    }
    renderTokenGrid();
    refreshCheckoutQuoteAndInvoice();
  }

  /* ========================================================================
     Live Quote & Solana Pay Invoice Synchronization (Mode 1)
     ======================================================================== */

  async function refreshCheckoutQuoteAndInvoice() {
    const seq = ++state.quoteSeq;

    if (state.quoteController) state.quoteController.abort();
    if (state.invoiceController) state.invoiceController.abort();
    state.quoteController = new AbortController();
    state.invoiceController = new AbortController();

    // Reset previous dry-run simulation state because bill/token changed
    state.activeSimulation = null;
    resetSimulationPanel();

    dom['guardrail-badge'].textContent = 'Checking live route...';
    dom['verify-mainnet-btn'].disabled = true;

    try {
      const quoteData = await fetchJson('/api/quote', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: state.quoteController.signal,
        body: JSON.stringify({
          currency: state.bill.currency,
          amount: Number(state.bill.amount),
          token_mint_or_symbol: state.selectedTokenKey,
          slippage_bps: 50,
          live: true,
        }),
      });

      if (seq !== state.quoteSeq) return;
      state.activeQuote = quoteData;
      renderQuoteResult(quoteData);

      // Update custom mint banner if active
      if (state.isCustomMintActive && quoteData.token) {
        dom['custom-token-label'].textContent = `${quoteData.token.symbol || 'Token'} \u00B7 ${shortenAddress(
          quoteData.token.mint,
          6,
          4
        )}`;
        dom['custom-token-bar'].classList.remove('is-hidden');
      }

      // Create/refresh live Solana Pay invoice & QR for this bill + token
      const invoiceData = await fetchJson('/api/invoices', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: state.invoiceController.signal,
        body: JSON.stringify({
          merchant_name: state.bill.merchant_name,
          item_label: state.bill.item_label,
          currency: state.bill.currency,
          amount: Number(state.bill.amount),
          payment_token:
            (quoteData.token && (quoteData.token.mint || quoteData.token.symbol)) ||
            state.selectedTokenKey,
          merchant_wallet: state.bill.merchant_wallet || undefined,
          slippage_bps: 50,
        }),
      });

      if (seq !== state.quoteSeq) return;
      state.activeInvoice = invoiceData;
      renderCheckoutInvoice(invoiceData, quoteData);
      renderMathDrawer(quoteData, invoiceData, state.activeSimulation);
      dom['verify-mainnet-btn'].disabled = false;
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (seq !== state.quoteSeq) return;
      renderQuoteError(err.message || 'Could not retrieve live quote.');
      dom['verify-mainnet-btn'].disabled = false;
    }
  }

  function renderQuoteError(message) {
    dom['guardrail-banner'].className = 'guardrail-banner status-blocked';
    dom['guardrail-icon'].innerHTML = ICON_SHIELD_BLOCK;
    dom['guardrail-badge'].textContent = 'Quote error';
    dom['guardrail-headline'].textContent = 'Could not price this token right now';
    dom['guardrail-explanation'].textContent = message;
    dom['switch-save-btn'].classList.add('is-hidden');
  }

  function renderQuoteResult(data) {
    const fiat = data.fiat || {};
    const token = data.token || {};
    const quote = data.quote || {};
    const guard = data.guardrail || {};

    const curCode = fiat.currency || state.bill.currency;
    const curSym = fiat.symbol || getCurrencyInfo(curCode).symbol;

    // 1. Update Bill Summary USDC settlement line with exact CoinGecko live FX
    dom['bill-fiat-amount'].textContent =
      fiat.formatted || formatFiat(fiat.amount, curCode, curSym, false);
    dom['bill-usdc-line'].textContent = `Exact $${formatNumber(
      fiat.usdc_settlement_amount,
      2,
      2
    )} USDC \u00B7 CoinGecko FX`;

    // Update header slot if newer
    if (Number.isFinite(Number(quote.context_slot)) && Number(quote.context_slot) > 0) {
      dom['header-slot-status'].textContent = `Slot ${Number(quote.context_slot).toLocaleString(
        'en-US'
      )}`;
    }

    // 2. Guardrail Banner
    const status = String(guard.status || 'READY').toUpperCase();
    const statusClass =
      status === 'BLOCKED'
        ? 'status-blocked'
        : status === 'CAUTION'
          ? 'status-caution'
          : 'status-ready';
    dom['guardrail-banner'].className = `guardrail-banner ${statusClass}`;
    dom['guardrail-icon'].innerHTML =
      status === 'BLOCKED'
        ? ICON_SHIELD_BLOCK
        : status === 'CAUTION'
          ? ICON_ALERT_TRIANGLE
          : ICON_CHECK_CIRCLE;

    dom['guardrail-badge'].textContent = guard.badge_label || status;
    dom['quote-source-tag'].textContent = quote.is_live ? 'Live Jupiter quote' : 'Snapshot quote';
    dom['guardrail-headline'].textContent = guard.headline || 'Ready to pay';
    dom['guardrail-explanation'].textContent = guard.explanation || '';

    const recSym = guard.recommended_switch_symbol;
    const savingsVal = Number(guard.savings_by_switching_fiat);
    if ((status === 'CAUTION' || status === 'BLOCKED') && recSym) {
      const saveStr =
        Number.isFinite(savingsVal) && savingsVal > 0.005
          ? `Switch to ${recSym} & save ${formatFiat(savingsVal, curCode, curSym, false)}`
          : `Switch to ${recSym}`;
      dom['switch-save-label'].textContent = saveStr;
      dom['switch-save-btn'].dataset.targetSymbol = recSym;
      dom['switch-save-btn'].classList.remove('is-hidden');
    } else {
      dom['switch-save-btn'].classList.add('is-hidden');
    }

    // 3. Receipt Math Rows
    const inputAmt = Number(quote.input_amount_human);
    const totalFiat = Number(quote.total_customer_fiat);
    dom['receipt-you-pay'].textContent = '';
    if (Number.isFinite(inputAmt) && inputAmt > 0) {
      const strongText = document.createTextNode(
        `${formatTokenAmount(inputAmt, token.symbol)} ${token.symbol || ''}`
      );
      dom['receipt-you-pay'].appendChild(strongText);
      if (Number.isFinite(totalFiat) && totalFiat > 0) {
        const muted = document.createElement('span');
        muted.className = 'receipt-fiat-muted';
        muted.textContent = `(~${formatFiat(totalFiat, curCode, curSym, false)})`;
        dom['receipt-you-pay'].appendChild(muted);
      }
    } else {
      dom['receipt-you-pay'].textContent = 'No safe swap route available';
    }

    // Extra conversion cost
    const extraFiat = Number(quote.extra_cost_fiat);
    const extraPct = Number(quote.extra_cost_pct);
    const extraEl = dom['receipt-extra-cost'];
    extraEl.className = 'receipt-value tabular';
    if (status === 'BLOCKED' && (!Number.isFinite(extraFiat) || extraPct >= 99)) {
      extraEl.textContent = 'Unsafe / No exit liquidity';
      extraEl.classList.add('cost-high');
    } else if (Number.isFinite(extraFiat) && Number.isFinite(extraPct)) {
      extraEl.textContent = `${formatFiat(extraFiat, curCode, curSym, false)} (${extraPct.toFixed(
        2
      )}%)`;
      if (extraPct <= 1.0 && status === 'READY') extraEl.classList.add('cost-low');
      else if (extraPct <= 4.0 && status !== 'BLOCKED') extraEl.classList.add('cost-mid');
      else extraEl.classList.add('cost-high');
    } else {
      extraEl.textContent = '--';
    }

    // Solana network fee & Savings vs traditional card
    const netFee = Number(quote.network_fee_usd);
    dom['receipt-network-fee'].textContent =
      !Number.isFinite(netFee) || netFee < 0.001 ? '< $0.001' : `$${netFee.toFixed(4)}`;

    const cardSave = Number(quote.savings_vs_card_fiat);
    if (Number.isFinite(cardSave) && cardSave > 0.01 && status !== 'BLOCKED') {
      dom['receipt-card-savings'].textContent = `Saves ${formatFiat(
        cardSave,
        curCode,
        curSym,
        false
      )} vs credit card`;
      dom['receipt-card-savings'].classList.remove('is-hidden');
    } else {
      dom['receipt-card-savings'].classList.add('is-hidden');
    }

    // Merchant receives exact USDC
    const outUsdc = Number(quote.output_usdc_human || fiat.usdc_settlement_amount);
    dom['receipt-merchant-usdc'].textContent = `Exact $${formatNumber(outUsdc, 2, 2)} USDC`;
    const isDirectUsdc = String(token.symbol || '').toUpperCase() === 'USDC';
    dom['receipt-settlement-note'].textContent = isDirectUsdc
      ? 'Direct USDC transfer on Solana'
      : 'Atomic swap-to-USDC settlement via Jupiter';

    // 4. 3-Token Quick Compare Row
    renderAlternatives(data.alternatives || [], curCode, curSym, token.symbol);

    // 5. QR Safety Veil for BLOCKED tokens
    const veilKey = `${state.bill.currency}:${state.bill.amount}:${token.mint || token.symbol}`;
    const showVeil = status === 'BLOCKED' && state.qrVeilDismissedKey !== veilKey;
    dom['qr-blocked-veil'].classList.toggle('is-hidden', !showVeil);
    if (showVeil) {
      const safeTarget = recSym || 'SOL';
      dom['qr-veil-switch-btn'].textContent = `Switch to ${safeTarget}`;
      dom['qr-veil-switch-btn'].dataset.targetSymbol = safeTarget;
    }

    // 6. Drawer Trigger Preview Meta
    const checks = guard.checks || [];
    const passedCount = checks.filter((c) => c.passed).length;
    dom['math-drawer-preview'].textContent = `${passedCount}/${checks.length} checks passed \u00B7 0.5% max slippage`;

    // Keep drawer in sync even before invoice returns
    renderMathDrawer(data, state.activeInvoice, state.activeSimulation);
  }

  function renderAlternatives(alternatives, curCode, curSym, currentSymbol) {
    const grid = dom['compare-grid'];
    grid.textContent = '';

    const items = alternatives.slice(0, 3);
    if (items.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'eyebrow-hint';
      empty.textContent = 'Comparison loading...';
      grid.appendChild(empty);
      return;
    }

    const activeUpper = String(currentSymbol || '').toUpperCase();
    for (const alt of items) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'compare-pill';
      if (String(alt.symbol || '').toUpperCase() === activeUpper) {
        btn.classList.add('is-selected');
      }

      const top = document.createElement('div');
      top.className = 'compare-top';

      const sym = document.createElement('span');
      sym.className = 'compare-sym';
      sym.textContent = alt.symbol;
      top.appendChild(sym);

      if (alt.is_best_value) {
        const best = document.createElement('span');
        best.className = 'best-value-tag';
        best.textContent = 'Best value';
        top.appendChild(best);
      }

      const bottom = document.createElement('div');
      bottom.className = 'compare-bottom';

      const total = document.createElement('span');
      total.className = 'compare-total tabular';
      total.textContent = formatFiat(alt.total_customer_fiat, curCode, curSym, false);

      const extra = document.createElement('span');
      extra.className = 'compare-extra tabular';
      const extraNum = Number(alt.extra_cost_fiat);
      extra.textContent =
        Number.isFinite(extraNum) && extraNum <= 0.005
          ? '+0.00 fee'
          : `+${formatFiat(extraNum, curCode, curSym, false)}`;

      bottom.appendChild(total);
      bottom.appendChild(extra);

      btn.appendChild(top);
      btn.appendChild(bottom);

      btn.addEventListener('click', () => {
        selectToken(alt.symbol, false);
      });

      grid.appendChild(btn);
    }
  }

  function renderCheckoutInvoice(invoice, _quote) {
    if (!invoice || !invoice.solana_pay) return;
    const sp = invoice.solana_pay;
    const svg =
      state.checkoutQrMode === 'transfer' ? sp.qr_transfer_svg : sp.qr_tx_request_svg;
    renderSafeQr(dom['checkout-qr-box'], svg);
  }

  function updateCheckoutQrToggleUI() {
    const isTx = state.checkoutQrMode === 'tx_request';
    dom['qr-mode-tx'].classList.toggle('is-active', isTx);
    dom['qr-mode-transfer'].classList.toggle('is-active', !isTx);
    if (state.activeInvoice) {
      renderCheckoutInvoice(state.activeInvoice, state.activeQuote);
    }
  }

  /* ========================================================================
     Live Solana Mainnet Dry-Run Simulation
     ======================================================================== */

  function resetSimulationPanel() {
    dom['verify-idle-state'].classList.remove('is-hidden');
    dom['verify-live-state'].classList.add('is-hidden');
    dom['verify-mainnet-label'].textContent = 'Verify on Solana Mainnet (Dry-Run)';
  }

  async function runMainnetSimulation() {
    if (!state.activeInvoice || !state.activeInvoice.invoice_id) {
      showToast('Waiting for invoice to finish preparing...', true);
      return;
    }

    dom['verify-mainnet-btn'].disabled = true;
    dom['verify-mainnet-label'].textContent = 'Simulating on Solana Mainnet...';

    try {
      const sim = await fetchJson(
        `/api/invoices/${encodeURIComponent(state.activeInvoice.invoice_id)}/simulate`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ payer_account: null }),
        }
      );

      state.activeSimulation = sim;
      renderSimulationResult(sim);
      renderMathDrawer(state.activeQuote, state.activeInvoice, sim);
      showToast('Solana Mainnet dry-run verification complete');
    } catch (err) {
      showToast(err.message || 'Mainnet simulation failed.', true);
    } finally {
      dom['verify-mainnet-btn'].disabled = false;
      dom['verify-mainnet-label'].textContent = 'Re-verify on Solana Mainnet (Dry-Run)';
    }
  }

  function renderSimulationResult(sim) {
    dom['verify-idle-state'].classList.add('is-hidden');
    dom['verify-live-state'].classList.remove('is-hidden');

    const badge = dom['sim-status-badge'];
    badge.className = 'verify-badge';

    const ok = !sim.err && String(sim.simulation_status || '').toLowerCase() !== 'error';
    if (ok && sim.simulated_on_mainnet) {
      badge.textContent = 'Verified on Mainnet';
    } else if (ok) {
      badge.textContent = 'Preflight Passed';
      badge.classList.add('is-warn');
    } else {
      badge.textContent = 'Simulation Warning';
      badge.classList.add('is-err');
    }

    const slot = Number(sim.slot);
    if (Number.isFinite(slot) && slot > 0) {
      const slotStr = slot.toLocaleString('en-US');
      dom['sim-slot'].textContent = `Slot ${slotStr}`;
      dom['header-slot-status'].textContent = `Slot ${slotStr}`;
    } else {
      dom['sim-slot'].textContent = 'Mainnet RPC';
    }

    if (sim.jupiter_program_invoked) {
      dom['sim-program'].textContent = 'JUP6 Atomic Swap';
    } else if (sim.settlement_mode) {
      dom['sim-program'].textContent = sim.settlement_mode;
    } else {
      dom['sim-program'].textContent = 'Direct USDC';
    }

    const units = Number(sim.units_consumed);
    dom['sim-units'].textContent =
      Number.isFinite(units) && units > 0 ? `${units.toLocaleString('en-US')} CU` : '--';

    const feeUsd = Number(sim.fee_usd);
    dom['sim-fee'].textContent =
      !Number.isFinite(feeUsd) || feeUsd < 0.001 ? '< $0.001' : `$${feeUsd.toFixed(4)}`;

    dom['sim-honesty-note'].textContent =
      sim.honesty_note || 'Dry-Run Simulation \u2014 Zero Real Funds Moved';
  }

  /* ========================================================================
     Progressive-Disclosure Math & Safety Drawer
     ======================================================================== */

  function renderMathDrawer(quoteData, invoiceData, simData) {
    // 1. Guardrail Checks
    const checksEl = dom['drawer-checks-list'];
    checksEl.textContent = '';
    const checks = (quoteData && quoteData.guardrail && quoteData.guardrail.checks) || [];
    if (checks.length === 0) {
      const p = document.createElement('div');
      p.className = 'eyebrow-hint';
      p.textContent = 'Safety checks will appear once quote loads.';
      checksEl.appendChild(p);
    } else {
      for (const chk of checks) {
        const row = document.createElement('div');
        row.className = 'check-item';

        const icon = document.createElement('span');
        icon.className = chk.passed ? 'check-icon is-pass' : 'check-icon is-fail';
        icon.innerHTML = chk.passed ? ICON_CHECK_SM : ICON_X_SM;

        const body = document.createElement('div');
        body.className = 'check-body';

        const label = document.createElement('span');
        label.className = 'check-label';
        label.textContent = chk.label;

        const detail = document.createElement('span');
        detail.className = 'check-detail';
        detail.textContent = chk.detail;

        body.appendChild(label);
        body.appendChild(detail);
        row.appendChild(icon);
        row.appendChild(body);
        checksEl.appendChild(row);
      }
    }

    // 2. Quote Math & Worst-Case Slippage Ceiling
    const quoteKv = dom['drawer-quote-kv'];
    quoteKv.textContent = '';
    if (quoteData && quoteData.quote && quoteData.token && quoteData.fiat) {
      const q = quoteData.quote;
      const t = quoteData.token;
      const f = quoteData.fiat;
      const rows = [
        ['Quote mode', `${q.swap_mode || 'ExactOut'} (${q.is_live ? 'Live' : 'Snapshot'})`],
        [
          'Worst-case ceiling (0.5% slippage)',
          Number.isFinite(Number(q.max_input_with_slippage_human))
            ? `${formatTokenAmount(q.max_input_with_slippage_human, t.symbol)} ${t.symbol}`
            : '--',
        ],
        [
          'Price impact',
          Number.isFinite(Number(q.price_impact_pct))
            ? `${Number(q.price_impact_pct).toFixed(2)}%`
            : '--',
        ],
        [
          'Pool liquidity (GeckoTerminal)',
          formatCompactUsd(t.reserve_usd),
        ],
        [
          '24h trading volume',
          formatCompactUsd(t.volume_24h_usd),
        ],
        [
          `CoinGecko FX (1 ${f.currency})`,
          `$${formatNumber(f.fx_rate_usd_per_fiat, 4, 6)} USD`,
        ],
        [
          'Traditional card fee (2.9% + $0.30)',
          formatFiat(q.traditional_card_fee_fiat, f.currency, f.symbol, false),
        ],
      ];
      for (const [k, v] of rows) {
        quoteKv.appendChild(buildKvRow(k, v, false));
      }
    }

    // 3. Jupiter Route Hops
    const hopsEl = dom['drawer-route-hops'];
    hopsEl.textContent = '';
    const hops = (quoteData && quoteData.quote && quoteData.quote.route_labels) || [];
    if (hops.length === 0) {
      const chip = document.createElement('span');
      chip.className = 'hop-chip';
      const isUsdc =
        quoteData &&
        quoteData.token &&
        String(quoteData.token.symbol || '').toUpperCase() === 'USDC';
      chip.textContent = isUsdc ? 'Direct SPL USDC Transfer' : 'No active route';
      hopsEl.appendChild(chip);
    } else {
      hops.forEach((hop, idx) => {
        if (idx > 0) {
          const arr = document.createElement('span');
          arr.className = 'hop-arrow';
          arr.textContent = '\u2192';
          hopsEl.appendChild(arr);
        }
        const chip = document.createElement('span');
        chip.className = 'hop-chip';
        chip.textContent = hop;
        hopsEl.appendChild(chip);
      });
    }

    // 4. Merchant Settlement Addresses
    const settleKv = dom['drawer-settlement-kv'];
    settleKv.textContent = '';
    if (invoiceData) {
      const rows = [
        ['Invoice ID', invoiceData.invoice_id || '--', true],
        ['Merchant wallet', shortenAddress(invoiceData.merchant_wallet, 8, 6), true],
        ['Merchant USDC ATA', shortenAddress(invoiceData.merchant_usdc_ata, 8, 6), true],
        ['Solana Pay reference', shortenAddress(invoiceData.reference_pubkey, 8, 6), true],
      ];
      for (const [k, v, isMono] of rows) {
        settleKv.appendChild(buildKvRow(k, v, isMono));
      }
    } else {
      settleKv.appendChild(buildKvRow('Status', 'Generating Solana Pay invoice...', false));
    }

    // 5. Mainnet Dry-Run Trace
    const simBox = dom['drawer-sim-summary'];
    simBox.textContent = '';
    if (!simData) {
      simBox.textContent =
        'Run "Verify on Solana Mainnet (Dry-Run)" to inspect live compute units, slot, and program logs.';
    } else {
      const meta = document.createElement('div');
      meta.className = 'kv-list';
      meta.appendChild(
        buildKvRow(
          'Mainnet Slot',
          Number.isFinite(Number(simData.slot))
            ? Number(simData.slot).toLocaleString('en-US')
            : '--',
          true
        )
      );
      meta.appendChild(
        buildKvRow(
          'Compute Units',
          Number.isFinite(Number(simData.units_consumed))
            ? `${Number(simData.units_consumed).toLocaleString('en-US')} CU`
            : '--',
          true
        )
      );
      meta.appendChild(
        buildKvRow(
          'Network Fee',
          `${Number(simData.fee_lamports || 5000).toLocaleString('en-US')} lamports (< $0.001)`,
          true
        )
      );
      if (Number.isFinite(Number(simData.swap_tx_bytes)) && Number(simData.swap_tx_bytes) > 0) {
        meta.appendChild(buildKvRow('Transaction Size', `${simData.swap_tx_bytes} bytes`, true));
      }
      simBox.appendChild(meta);

      const logs = Array.isArray(simData.logs_excerpt)
        ? simData.logs_excerpt.join('\n')
        : typeof simData.logs_excerpt === 'string'
          ? simData.logs_excerpt
          : '';
      if (logs) {
        const pre = document.createElement('pre');
        pre.className = 'sim-log-pre';
        pre.textContent = logs;
        simBox.appendChild(pre);
      }
    }
  }

  function buildKvRow(key, value, isMono) {
    const row = document.createElement('div');
    row.className = 'kv-row';
    const kEl = document.createElement('span');
    kEl.className = 'kv-k';
    kEl.textContent = key;
    const vEl = document.createElement('span');
    vEl.className = isMono ? 'kv-v mono tabular' : 'kv-v tabular';
    vEl.textContent = value;
    row.appendChild(kEl);
    row.appendChild(vEl);
    return row;
  }

  /* ========================================================================
     Check My Wallet (Read-only SPL + Token-2022 Scanner)
     ======================================================================== */

  function renderDemoWallets(wallets) {
    const list = dom['demo-wallets-list'];
    list.textContent = '';
    for (const w of wallets) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'demo-wallet-btn';

      const lbl = document.createElement('span');
      lbl.className = 'demo-wallet-label';
      lbl.textContent = w.label;

      const note = document.createElement('span');
      note.className = 'demo-wallet-note';
      note.textContent = w.note || shortenAddress(w.address, 6, 4);

      btn.appendChild(lbl);
      btn.appendChild(note);

      btn.addEventListener('click', () => {
        dom['wallet-address-input'].value = w.address;
        scanWalletAddress(w.address, false);
      });
      list.appendChild(btn);
    }
  }

  async function scanWalletAddress(rawAddress, backgroundRefresh) {
    const addr = String(rawAddress || '').trim();
    if (!BASE58_RE.test(addr)) {
      if (!backgroundRefresh) {
        dom['wallet-results-empty'].classList.remove('is-hidden');
        dom['wallet-results-list'].classList.add('is-hidden');
        dom['wallet-results-empty'].textContent =
          'Enter a valid Solana Base58 wallet address (32-44 characters).';
      }
      return;
    }

    if (!backgroundRefresh) {
      dom['wallet-scan-submit'].disabled = true;
      dom['wallet-scan-submit'].textContent = 'Scanning...';
      dom['wallet-results-empty'].classList.remove('is-hidden');
      dom['wallet-results-list'].classList.add('is-hidden');
      dom['wallet-results-empty'].textContent =
        'Reading live SPL and Token-2022 balances from Solana Mainnet...';
    }

    try {
      const qs = new URLSearchParams({
        currency: state.bill.currency,
        amount: String(state.bill.amount),
      });
      const data = await fetchJson(
        `/api/wallet/${encodeURIComponent(addr)}/pay-options?${qs.toString()}`
      );

      state.activeWalletAddress = data.wallet_address || addr;
      state.walletScan = data;
      state.walletOptionMap.clear();
      for (const opt of data.can_pay_options || []) {
        state.walletOptionMap.set(String(opt.symbol || '').toUpperCase(), opt);
      }

      renderWalletResults(data);
      updateWalletActiveBar(data);
      renderTokenGrid();
    } catch (err) {
      if (!backgroundRefresh) {
        dom['wallet-results-empty'].classList.remove('is-hidden');
        dom['wallet-results-list'].classList.add('is-hidden');
        dom['wallet-results-empty'].textContent =
          err.message || 'Could not scan this wallet on Solana Mainnet.';
      }
    } finally {
      if (!backgroundRefresh) {
        dom['wallet-scan-submit'].disabled = false;
        dom['wallet-scan-submit'].textContent = 'Scan Wallet';
      }
    }
  }

  function renderWalletResults(data) {
    const options = data.can_pay_options || [];
    const cur = getCurrencyInfo(state.bill.currency);
    const list = dom['wallet-results-list'];
    list.textContent = '';

    dom['wallet-results-empty'].classList.add('is-hidden');
    list.classList.remove('is-hidden');

    const summary = document.createElement('div');
    summary.className = 'wallet-summary-row';
    const leftSum = document.createElement('span');
    leftSum.className = 'mono';
    leftSum.textContent = shortenAddress(data.wallet_address, 6, 5);
    const rightSum = document.createElement('span');
    rightSum.className = 'tabular';
    const coverCount = options.filter((o) => o.can_cover_bill).length;
    rightSum.textContent = `${formatTokenAmount(data.sol_balance, 'SOL')} SOL \u00B7 ${coverCount} can cover bill`;
    summary.appendChild(leftSum);
    summary.appendChild(rightSum);
    list.appendChild(summary);

    if (options.length === 0) {
      const none = document.createElement('div');
      none.className = 'wallet-results-empty';
      none.textContent = 'No supported consumer tokens found in this wallet.';
      list.appendChild(none);
      return;
    }

    for (const opt of options) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'wallet-opt-row';
      btn.disabled = !opt.can_cover_bill;

      const left = document.createElement('div');
      left.className = 'wallet-opt-left';

      const title = document.createElement('div');
      title.className = 'wallet-opt-title';
      title.textContent = `${opt.symbol} \u00B7 ${opt.name}`;
      if (opt.is_best_value && opt.can_cover_bill) {
        const tag = document.createElement('span');
        tag.className = 'best-value-tag';
        tag.textContent = 'Cheapest in wallet';
        title.appendChild(tag);
      }

      const sub = document.createElement('div');
      sub.className = 'wallet-opt-sub tabular';
      sub.textContent = `Balance: ${formatTokenAmount(opt.balance_human, opt.symbol)} ${
        opt.symbol
      } (${formatFiat(opt.balance_fiat, cur.code, cur.symbol, false)})`;

      left.appendChild(title);
      left.appendChild(sub);

      const right = document.createElement('div');
      right.className = 'wallet-opt-right';

      const total = document.createElement('span');
      total.className = 'wallet-opt-total tabular';
      total.textContent = opt.can_cover_bill
        ? formatFiat(opt.estimated_total_fiat, cur.code, cur.symbol, false)
        : 'Insufficient';

      const st = document.createElement('span');
      st.className = opt.can_cover_bill
        ? 'wallet-opt-status can-pay'
        : 'wallet-opt-status no-cover';
      st.textContent = opt.can_cover_bill ? 'Use this token' : 'Below bill amount';

      right.appendChild(total);
      right.appendChild(st);

      btn.appendChild(left);
      btn.appendChild(right);

      btn.addEventListener('click', () => {
        selectToken(opt.symbol, false);
        closeWalletModal();
        showToast(`Switched to ${opt.symbol} from your wallet`);
      });

      list.appendChild(btn);
    }
  }

  function updateWalletActiveBar(data) {
    if (!data) {
      dom['wallet-active-bar'].classList.add('is-hidden');
      dom['open-wallet-btn'].classList.remove('is-active-wallet');
      dom['wallet-btn-label'].textContent = 'Check My Wallet';
      return;
    }

    const coverCount = (data.can_pay_options || []).filter((o) => o.can_cover_bill).length;
    dom['wallet-active-text'].textContent = `Wallet ${shortenAddress(
      data.wallet_address,
      4,
      4
    )} \u00B7 ${coverCount} token${coverCount === 1 ? '' : 's'} can pay`;
    dom['wallet-active-bar'].classList.remove('is-hidden');
    dom['open-wallet-btn'].classList.add('is-active-wallet');
    dom['wallet-btn-label'].textContent = 'Wallet Checked';
  }

  function clearWalletScan() {
    state.activeWalletAddress = '';
    state.walletScan = null;
    state.walletOptionMap.clear();
    dom['wallet-address-input'].value = '';
    dom['wallet-results-list'].classList.add('is-hidden');
    dom['wallet-results-empty'].classList.remove('is-hidden');
    dom['wallet-results-empty'].textContent =
      'Pick a demo wallet above or paste your address to rank the cheapest tokens you already hold.';
    updateWalletActiveBar(null);
    renderTokenGrid();
  }

  /* ========================================================================
     Mode 2: Merchant POS Bill Builder
     ======================================================================== */

  function renderBuilderCurrencies(currencies) {
    const grid = dom['builder-currency-grid'];
    grid.textContent = '';

    for (const cur of currencies) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.role = 'radio';
      const isActive = cur.code === state.builderCurrency;
      btn.setAttribute('aria-checked', String(isActive));
      btn.className = isActive ? 'currency-pill is-active' : 'currency-pill';
      btn.dataset.currency = cur.code;

      const codeEl = document.createElement('span');
      codeEl.className = 'currency-code';
      codeEl.textContent = cur.code;

      const symEl = document.createElement('span');
      symEl.className = 'currency-sym';
      symEl.textContent = cur.symbol;

      btn.appendChild(codeEl);
      btn.appendChild(symEl);

      btn.addEventListener('click', () => {
        selectBuilderCurrency(cur.code);
      });
      grid.appendChild(btn);
    }

    const activeCur = getCurrencyInfo(state.builderCurrency);
    dom['builder-currency-symbol'].textContent = activeCur.symbol;
    if (activeCur.sample_amount) {
      dom['builder-amount'].value = String(activeCur.sample_amount);
    }
    updateBuilderFxPreview();
  }

  function selectBuilderCurrency(code) {
    state.builderCurrency = code;
    const cur = getCurrencyInfo(code);
    dom['builder-currency-symbol'].textContent = cur.symbol;

    const pills = dom['builder-currency-grid'].querySelectorAll('.currency-pill');
    pills.forEach((p) => {
      const active = p.dataset.currency === code;
      p.classList.toggle('is-active', active);
      p.setAttribute('aria-checked', String(active));
    });

    if (cur.sample_amount) {
      dom['builder-amount'].value = String(cur.sample_amount);
    }
    updateBuilderFxPreview();
  }

  function updateBuilderFxPreview() {
    const cur = getCurrencyInfo(state.builderCurrency);
    const amount = parseFloat(dom['builder-amount'].value);
    const usdcUsd = Number((state.catalog && state.catalog.usdc_usd) || 1);
    const merchantName = dom['builder-merchant-name'].value.trim() || 'Your Shop';
    const itemLabel = dom['builder-item-label'].value.trim() || 'Checkout item';

    dom['preview-merchant-name'].textContent = merchantName;
    dom['preview-item-label'].textContent = itemLabel;

    if (Number.isFinite(amount) && amount > 0) {
      const usdc = (amount * Number(cur.usd_per_unit || 1)) / (usdcUsd || 1);
      dom['builder-usdc-preview'].textContent = `Settles as $${formatNumber(usdc, 2, 2)} USDC`;
      dom['preview-fiat-amount'].textContent = formatFiat(amount, cur.code, cur.symbol, false);
      dom['preview-usdc-amount'].textContent = `Exact $${formatNumber(usdc, 2, 2)} USDC`;
      dom['preview-fx-rate'].textContent = `1 ${cur.code} = $${formatNumber(
        cur.usd_per_unit,
        4,
        6
      )}`;
    } else {
      dom['builder-usdc-preview'].textContent = 'Enter a valid amount';
      dom['preview-fiat-amount'].textContent = '--';
      dom['preview-usdc-amount'].textContent = 'Exact -- USDC';
    }
  }

  async function generateBuilderInvoice(silent) {
    const amount = parseFloat(dom['builder-amount'].value);
    const merchantName = dom['builder-merchant-name'].value.trim();
    const itemLabel = dom['builder-item-label'].value.trim();
    const wallet = dom['builder-wallet'].value.trim();

    dom['builder-error-msg'].classList.add('is-hidden');

    if (!Number.isFinite(amount) || amount <= 0) {
      showBuilderError('Enter a bill amount greater than zero.');
      return;
    }
    if (!merchantName) {
      showBuilderError('Enter a merchant or shop name.');
      return;
    }
    if (!itemLabel) {
      showBuilderError('Enter a brief description for this bill.');
      return;
    }
    if (wallet && !BASE58_RE.test(wallet)) {
      showBuilderError('Receiving Solana wallet must be a valid Base58 address or left blank.');
      return;
    }

    dom['builder-generate-btn'].disabled = true;
    dom['builder-generate-label'].textContent = 'Generating QR...';

    try {
      const inv = await fetchJson('/api/invoices', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          merchant_name: merchantName,
          item_label: itemLabel,
          currency: state.builderCurrency,
          amount: amount,
          payment_token: 'USDC',
          merchant_wallet: wallet || undefined,
          slippage_bps: 50,
        }),
      });

      state.builderInvoice = inv;
      renderBuilderInvoicePreview(inv);
      if (!silent) {
        showToast('Solana Pay checkout created');
      }
    } catch (err) {
      showBuilderError(err.message || 'Could not generate checkout invoice.');
    } finally {
      dom['builder-generate-btn'].disabled = false;
      dom['builder-generate-label'].textContent = 'Generate Solana Pay Checkout';
    }
  }

  function showBuilderError(msg) {
    dom['builder-error-msg'].textContent = msg;
    dom['builder-error-msg'].classList.remove('is-hidden');
  }

  function renderBuilderInvoicePreview(inv) {
    if (!inv) return;
    const sp = inv.solana_pay || {};
    const qs = inv.quote_summary || {};
    const cur = getCurrencyInfo(state.builderCurrency);

    dom['preview-merchant-name'].textContent = inv.merchant_name;
    dom['preview-item-label'].textContent = inv.item_label;
    dom['preview-invoice-id'].textContent = inv.invoice_id || '--';
    dom['preview-merchant-ata'].textContent = shortenAddress(inv.merchant_usdc_ata, 8, 6);

    const amt = parseFloat(dom['builder-amount'].value);
    if (Number.isFinite(amt) && amt > 0) {
      dom['preview-fiat-amount'].textContent = formatFiat(amt, cur.code, cur.symbol, false);
    }
    if (Number.isFinite(Number(qs.usdc_settlement_amount))) {
      dom['preview-usdc-amount'].textContent = `Exact $${formatNumber(
        qs.usdc_settlement_amount,
        2,
        2
      )} USDC`;
    }

    const svg =
      state.builderQrMode === 'transfer' ? sp.qr_transfer_svg : sp.qr_tx_request_svg;
    renderSafeQr(dom['builder-qr-box'], svg);

    const shareUrl = buildShareUrl({
      invoice_id: inv.invoice_id,
      merchant_name: inv.merchant_name,
      item_label: inv.item_label,
      currency: state.builderCurrency,
      amount: amt,
      merchant_wallet: inv.merchant_wallet,
    });
    dom['builder-share-url'].value = shareUrl;
  }

  function updateBuilderQrToggleUI() {
    const isTx = state.builderQrMode === 'tx_request';
    dom['builder-qr-tx'].classList.toggle('is-active', isTx);
    dom['builder-qr-transfer'].classList.toggle('is-active', !isTx);
    if (state.builderInvoice) {
      renderBuilderInvoicePreview(state.builderInvoice);
    }
  }

  function previewBuilderAsCustomer() {
    const amount = parseFloat(dom['builder-amount'].value);
    const merchantName = dom['builder-merchant-name'].value.trim() || 'Merchant Bill';
    const itemLabel = dom['builder-item-label'].value.trim() || 'Checkout item';
    const wallet =
      (state.builderInvoice && state.builderInvoice.merchant_wallet) ||
      dom['builder-wallet'].value.trim() ||
      state.bill.merchant_wallet;
    const ata = (state.builderInvoice && state.builderInvoice.merchant_usdc_ata) || '';

    if (!Number.isFinite(amount) || amount <= 0) {
      showBuilderError('Enter a valid amount before previewing.');
      return;
    }

    state.activePresetId = null;
    state.isCustomBill = true;
    state.bill = {
      merchant_name: merchantName,
      item_label: itemLabel,
      currency: state.builderCurrency,
      amount: amount,
      merchant_wallet: wallet,
      merchant_usdc_ata: ata,
    };
    state.qrVeilDismissedKey = null;

    renderBillHeader();
    renderPresetActiveState();
    setMode('checkout');
    refreshCheckoutQuoteAndInvoice();
    if (state.activeWalletAddress) {
      scanWalletAddress(state.activeWalletAddress, true);
    }
    showToast('Loaded your merchant bill into Customer Checkout');
  }

  function buildShareUrl(info) {
    const url = new URL(window.location.origin + '/');
    if (info.invoice_id) {
      url.searchParams.set('invoice', info.invoice_id);
    }
    url.searchParams.set('currency', info.currency || state.bill.currency);
    url.searchParams.set('amount', String(info.amount || state.bill.amount));
    if (info.merchant_name) url.searchParams.set('merchant', info.merchant_name);
    if (info.item_label) url.searchParams.set('item', info.item_label);
    return url.toString();
  }

  /* ========================================================================
     Event Binding
     ======================================================================== */

  function bindEvents() {
    // Theme toggle
    dom['theme-toggle-btn'].addEventListener('click', toggleTheme);

    // 2-Mode Switcher
    dom['tab-checkout'].addEventListener('click', () => setMode('checkout'));
    dom['tab-builder'].addEventListener('click', () => setMode('builder'));

    // Single Header CTA: Share Checkout Link
    dom['header-share-btn'].addEventListener('click', () => {
      if (state.mode === 'builder' && dom['builder-share-url'].value) {
        copyToClipboard(
          dom['builder-share-url'].value,
          dom['header-share-label'],
          'Share Link',
          'Checkout link copied'
        );
        return;
      }
      const shareUrl = buildShareUrl({
        invoice_id: state.activeInvoice && state.activeInvoice.invoice_id,
        merchant_name: state.bill.merchant_name,
        item_label: state.bill.item_label,
        currency: state.bill.currency,
        amount: state.bill.amount,
      });
      copyToClipboard(shareUrl, dom['header-share-label'], 'Share Link', 'Checkout link copied');
    });

    // Category Tabs
    dom['category-tabs'].addEventListener('click', (e) => {
      const btn = e.target.closest('.cat-pill');
      if (!btn) return;
      state.activeCategory = btn.dataset.category;
      updateCategoryTabUI();
      renderTokenGrid();
    });

    // Custom Solana Mint Form
    dom['custom-mint-form'].addEventListener('submit', (e) => {
      e.preventDefault();
      const mint = dom['custom-mint-input'].value.trim();
      if (!BASE58_RE.test(mint)) {
        showToast('Paste a valid Solana token mint address (32-44 Base58 chars).', true);
        return;
      }
      const existing = state.tokenByMint.get(mint);
      if (existing) {
        selectToken(existing.symbol, false);
        showToast(`Selected ${existing.symbol} from catalog`);
      } else {
        selectToken(mint, true);
      }
    });

    dom['custom-token-clear-btn'].addEventListener('click', () => {
      dom['custom-mint-input'].value = '';
      selectToken(state.tokenBySymbol.has('SOL') ? 'SOL' : 'USDC', false);
    });

    // Switch-to-Save Guardrail Button
    dom['switch-save-btn'].addEventListener('click', () => {
      const target = dom['switch-save-btn'].dataset.targetSymbol || 'SOL';
      selectToken(target, false);
      showToast(`Switched to ${target}`);
    });

    // QR Safety Veil Actions
    dom['qr-veil-switch-btn'].addEventListener('click', () => {
      const target = dom['qr-veil-switch-btn'].dataset.targetSymbol || 'SOL';
      selectToken(target, false);
      showToast(`Switched to ${target}`);
    });

    dom['qr-veil-reveal-btn'].addEventListener('click', () => {
      const t = (state.activeQuote && state.activeQuote.token) || {};
      state.qrVeilDismissedKey = `${state.bill.currency}:${state.bill.amount}:${
        t.mint || t.symbol || state.selectedTokenKey
      }`;
      dom['qr-blocked-veil'].classList.add('is-hidden');
    });

    // Checkout QR Mode Toggle & Copy
    dom['qr-mode-tx'].addEventListener('click', () => {
      state.checkoutQrMode = 'tx_request';
      updateCheckoutQrToggleUI();
    });

    dom['qr-mode-transfer'].addEventListener('click', () => {
      state.checkoutQrMode = 'transfer';
      updateCheckoutQrToggleUI();
    });

    dom['copy-checkout-uri-btn'].addEventListener('click', () => {
      const sp = state.activeInvoice && state.activeInvoice.solana_pay;
      const link = sp
        ? state.checkoutQrMode === 'transfer'
          ? sp.transfer_uri
          : sp.transaction_request_url
        : '';
      copyToClipboard(
        link,
        dom['copy-checkout-uri-label'],
        'Copy Payment Link',
        'Solana Pay link copied'
      );
    });

    // Mainnet Dry-Run Simulation
    dom['verify-mainnet-btn'].addEventListener('click', runMainnetSimulation);

    // Progressive-Disclosure Math & Safety Drawer
    dom['math-drawer-trigger'].addEventListener('click', openMathDrawer);
    dom['close-math-drawer'].addEventListener('click', closeMathDrawer);
    dom['math-drawer'].addEventListener('click', (e) => {
      if (e.target === dom['math-drawer']) closeMathDrawer();
    });

    // Wallet Modal
    dom['open-wallet-btn'].addEventListener('click', openWalletModal);
    dom['wallet-reopen-btn'].addEventListener('click', openWalletModal);
    dom['wallet-clear-btn'].addEventListener('click', clearWalletScan);
    dom['close-wallet-modal'].addEventListener('click', closeWalletModal);
    dom['wallet-modal'].addEventListener('click', (e) => {
      if (e.target === dom['wallet-modal']) closeWalletModal();
    });
    dom['wallet-lookup-form'].addEventListener('submit', (e) => {
      e.preventDefault();
      scanWalletAddress(dom['wallet-address-input'].value, false);
    });

    // Mode 2 Merchant Builder Events
    dom['builder-amount'].addEventListener('input', updateBuilderFxPreview);
    dom['builder-merchant-name'].addEventListener('input', updateBuilderFxPreview);
    dom['builder-item-label'].addEventListener('input', updateBuilderFxPreview);

    dom['builder-sample-btn'].addEventListener('click', () => {
      const cur = getCurrencyInfo(state.builderCurrency);
      dom['builder-amount'].value = String(cur.sample_amount || 15);
      updateBuilderFxPreview();
    });

    dom['builder-form'].addEventListener('submit', (e) => {
      e.preventDefault();
      generateBuilderInvoice(false);
    });

    dom['builder-qr-tx'].addEventListener('click', () => {
      state.builderQrMode = 'tx_request';
      updateBuilderQrToggleUI();
    });

    dom['builder-qr-transfer'].addEventListener('click', () => {
      state.builderQrMode = 'transfer';
      updateBuilderQrToggleUI();
    });

    dom['builder-copy-link-btn'].addEventListener('click', () => {
      copyToClipboard(
        dom['builder-share-url'].value,
        dom['builder-copy-link-btn'],
        'Copy',
        'Shareable bill link copied'
      );
    });

    dom['builder-copy-uri-btn'].addEventListener('click', () => {
      const sp = state.builderInvoice && state.builderInvoice.solana_pay;
      const uri = sp
        ? state.builderQrMode === 'transfer'
          ? sp.transfer_uri
          : sp.transaction_request_url
        : '';
      copyToClipboard(
        uri,
        dom['builder-copy-uri-btn'],
        'Copy Solana Pay URI',
        'Solana Pay URI copied'
      );
    });

    dom['preview-as-customer-btn'].addEventListener('click', previewBuilderAsCustomer);

    // Global Escape Key Handler (Closes active overlay cleanly)
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return;
      if (dom['wallet-modal'].classList.contains('is-open')) {
        closeWalletModal();
      } else if (dom['math-drawer'].classList.contains('is-open')) {
        closeMathDrawer();
      }
    });
  }

  /* ========================================================================
     Bootstrap
     ======================================================================== */

  async function init() {
    cacheDom();
    bindEvents();
    try {
      await loadCatalog();
    } catch (err) {
      dom['bill-merchant-name'].textContent = 'PebblePay';
      dom['bill-item-label'].textContent = 'Waiting for backend API connection';
      renderQuoteError(err.message || 'Could not load catalog from /api/catalog.');
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
