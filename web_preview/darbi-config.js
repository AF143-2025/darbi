/* DARBI global phone / currency / locale config — shared by customer,
 * captain and admin web apps.
 *
 * Values come from GET /api/v1/config/public (default_country_code,
 * currency, currency_symbol, locale), which the server resolves from
 * DARBI_DEFAULT_COUNTRY_CODE / DARBI_CURRENCY / DARBI_CURRENCY_SYMBOL /
 * DARBI_LOCALE env vars, then admin settings. Until that loads (or if it
 * fails) the historic Iraqi defaults apply: +964 / IQD / د.ع / ar_IQ.
 *
 * Phone numbers are accepted worldwide in E.164 (+<country><national>,
 * 7-15 digits); local-format numbers are completed with the configured
 * default country code. This mirrors darbi_server/security.py
 * normalize_phone() — keep the two in sync.
 */
(function () {
  'use strict';

  var DEFAULTS = {
    defaultCountryCode: '+964',
    currency: 'IQD',
    currencySymbol: 'د.ع',
    locale: 'ar_IQ'
  };
  var current = Object.assign({}, DEFAULTS);
  /* Original static-label text, so currency labels can be re-rendered
   * when the config arrives or the UI language toggles. */
  var originalText = typeof WeakMap !== 'undefined' ? new WeakMap() : null;

  function validCountryCode(v) {
    return typeof v === 'string' && /^\+[1-9][0-9]{0,2}$/.test(v.trim()) ? v.trim() : null;
  }
  function validCurrency(v) {
    return typeof v === 'string' && /^[A-Za-z]{3}$/.test(v.trim()) ? v.trim().toUpperCase() : null;
  }
  function validLocale(v) {
    return typeof v === 'string' && /^[A-Za-z]{2,3}([_-][A-Za-z]{2,4})?$/.test(v.trim())
      ? v.trim().replace('-', '_') : null;
  }

  function intlLocale(lang) {
    /* Configured locale for Arabic UI; plain English for the EN toggle.
     * Latin digits always (prices/phones stay readable in RTL). */
    var base = lang === 'en' ? 'en' : current.locale.replace('_', '-');
    return base + '-u-nu-latn';
  }

  function currencyLabel(lang) {
    /* Arabic UI shows the configured symbol, English the ISO code —
     * the historic د.ع / IQD behaviour, generalized. */
    return lang === 'en' ? current.currency : current.currencySymbol;
  }

  function formatMoney(val, lang) {
    var num = Number(val) || 0;
    var digits = 0;
    try {
      digits = new Intl.NumberFormat(intlLocale(lang), {
        style: 'currency', currency: current.currency
      }).resolvedOptions().maximumFractionDigits;
    } catch (_) { digits = current.currency === 'IQD' ? 0 : 2; }
    var text;
    try {
      text = new Intl.NumberFormat(intlLocale(lang), {
        minimumFractionDigits: digits, maximumFractionDigits: digits
      }).format(num);
    } catch (_) {
      text = String(Math.round(num));
    }
    return text + ' ' + currencyLabel(lang);
  }

  function isIraqiMobileNational(national) {
    return /^7[3-9][0-9]{8}$/.test(national);
  }

  /* Normalize to E.164 or return null. Mirrors the server. */
  function normalizePhone(raw) {
    var value = String(raw == null ? '' : raw).replace(/[\s\-().]/g, '');
    if (!value) return null;
    var cc = current.defaultCountryCode;
    var ccDigits = cc.slice(1);
    if (value.indexOf('00') === 0) value = '+' + value.slice(2);
    if (value.charAt(0) === '+') {
      return /^\+[1-9][0-9]{6,14}$/.test(value) ? value : null;
    }
    if (!/^[0-9]+$/.test(value)) return null;
    function withCc(national) {
      var candidate = cc + national;
      return /^\+[1-9][0-9]{6,14}$/.test(candidate) ? candidate : null;
    }
    if (value.charAt(0) === '0') {
      var national0 = value.slice(1);
      if (cc === '+964') return isIraqiMobileNational(national0) ? withCc(national0) : null;
      return national0.length >= 6 ? withCc(national0) : null;
    }
    if (value.indexOf(ccDigits) === 0 && value.length > ccDigits.length) {
      var nationalIntl = value.slice(ccDigits.length);
      if (cc === '+964') {
        if (isIraqiMobileNational(nationalIntl)) return '+' + value;
      } else if (nationalIntl.length >= 7 && /^\+[1-9][0-9]{6,14}$/.test('+' + value)) {
        return '+' + value;
      }
    }
    if (cc === '+964') return isIraqiMobileNational(value) ? withCc(value) : null;
    return value.length >= 7 ? withCc(value) : null;
  }

  function phonePlaceholder() {
    return current.defaultCountryCode === '+964'
      ? '07701234567'
      : current.defaultCountryCode + '…';
  }

  /* Reflect config in static markup: country-code prefixes, phone
   * placeholders, and hard-coded currency labels (د.ع / IQD in static
   * HTML) become the configured symbol/code. Dynamic amounts go
   * through formatMoney() instead. */
  function applyToDom(lang) {
    if (typeof document === 'undefined') return;
    document.querySelectorAll('[data-darbi-country-code]').forEach(function (el) {
      el.textContent = current.defaultCountryCode;
    });
    document.querySelectorAll('[data-darbi-phone-input]').forEach(function (el) {
      el.setAttribute('placeholder', phonePlaceholder());
    });
    if (!document.body || !originalText) return;
    var label = currencyLabel(lang);
    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
      acceptNode: function (node) {
        var parent = node.parentElement;
        if (!parent || /^(SCRIPT|STYLE|TEXTAREA)$/.test(parent.tagName)) {
          return NodeFilter.FILTER_REJECT;
        }
        if (!originalText.has(node)) {
          /* Only static currency labels: "(د.ع)", "(IQD)", "0 د.ع",
           * or a bare symbol/code — never user-generated text that
           * merely mentions a currency. */
          if (!/\(د\.ع\)|\(IQD\)|^\s*[\d,]+\s+(د\.ع|IQD)\b|^\s*(د\.ع|IQD)\s*$/.test(node.nodeValue)) {
            return NodeFilter.FILTER_REJECT;
          }
          originalText.set(node, node.nodeValue);
        }
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(function (node) {
      node.nodeValue = originalText.get(node)
        .replace(/د\.ع/g, label)
        .replace(/\bIQD\b/g, label);
    });
  }

  /* Apply a /config/public payload (or any subset). Returns current. */
  function apply(cfg, lang) {
    cfg = cfg || {};
    current.defaultCountryCode = validCountryCode(cfg.default_country_code) || current.defaultCountryCode;
    current.currency = validCurrency(cfg.currency) || current.currency;
    if (typeof cfg.currency_symbol === 'string' && cfg.currency_symbol.trim()) {
      current.currencySymbol = cfg.currency_symbol.trim().slice(0, 12);
    }
    current.locale = validLocale(cfg.locale) || current.locale;
    applyToDom(lang);
    return current;
  }

  window.DarbiConfig = {
    defaults: DEFAULTS,
    current: function () { return Object.assign({}, current); },
    apply: apply,
    applyToDom: applyToDom,
    formatMoney: formatMoney,
    currencyLabel: currencyLabel,
    intlLocale: intlLocale,
    normalizePhone: normalizePhone,
    phonePlaceholder: phonePlaceholder
  };
})();
