/**
 * bakong_client.js — Reusable ES-module client for the Bakong Pay REST API.
 *
 * Requires Node.js >= 18 (built-in fetch).
 *
 * Usage:
 *   import { BakongClient } from './bakong_client.js';
 *   const client = new BakongClient({ apiKey: 'your_key' });
 *   const qr = await client.createQr({ bankAccount: '000123456', amount: 1.5 });
 */

export class BakongAPIError extends Error {
  constructor(message, statusCode = 0) {
    super(message);
    this.name = 'BakongAPIError';
    this.statusCode = statusCode;
  }
}

export class BakongClient {
  /**
   * @param {object} opts
   * @param {string} opts.apiKey
   * @param {string} [opts.baseUrl]
   * @param {number} [opts.timeoutMs]
   */
  constructor({ apiKey, baseUrl = 'http://127.0.0.1:5000/api/v1', timeoutMs = 30_000 } = {}) {
    this.apiKey    = apiKey;
    this.baseUrl   = baseUrl.replace(/\/$/, '');
    this.timeoutMs = timeoutMs;
  }

  // ── Low-level ─────────────────────────────────────────────────────────

  _url(path) {
    return `${this.baseUrl}/${path.replace(/^\//, '')}`;
  }

  async _request(method, path, body) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);

    const init = {
      method,
      signal: controller.signal,
      headers: {
        'Accept':       'application/json',
        'X-API-Key':    this.apiKey,
      },
    };

    if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }

    let resp;
    try {
      resp = await fetch(this._url(path), init);
    } finally {
      clearTimeout(timer);
    }

    let data;
    try {
      data = await resp.json();
    } catch {
      if (!resp.ok) throw new BakongAPIError(resp.statusText, resp.status);
      return {};
    }

    if (!resp.ok) {
      throw new BakongAPIError(data?.error ?? resp.statusText, resp.status);
    }
    if (data?.error) {
      throw new BakongAPIError(data.error, resp.status);
    }
    return data;
  }

  // ── Public API ────────────────────────────────────────────────────────

  /** GET /health */
  health() {
    return this._request('GET', '/health');
  }

  /**
   * POST /qr — Generate a KHQR payment QR code.
   *
   * @param {object} params
   * @param {string} [params.bankAccount]
   * @param {string} [params.merchantName]
   * @param {string} [params.merchantCity]
   * @param {number} [params.amount]       0 → static/open-amount QR
   * @param {string} [params.currency]     'USD' | 'KHR'
   * @param {string} [params.billNumber]
   * @param {string} [params.storeLabel]
   * @param {string} [params.phoneNumber]
   * @param {string} [params.terminalLabel]
   * @param {boolean}[params.static]
   * @param {number} [params.expiration]   days
   * @param {boolean}[params.saveImage]
   * @returns {Promise<{qr:string, md5:string, deeplink:string|null, image_path:string|null}>}
   */
  createQr({
    bankAccount   = '',
    merchantName  = '',
    merchantCity  = 'Phnom Penh',
    amount        = 0,
    currency      = 'USD',
    billNumber    = '',
    storeLabel    = '',
    phoneNumber   = '',
    terminalLabel = '',
    static: isStatic = false,
    expiration    = 2,
    saveImage     = true,
  } = {}) {
    const body = {
      bank_account:   bankAccount,
      merchant_name:  merchantName,
      merchant_city:  merchantCity,
      amount,
      currency,
      static:         isStatic,
      expiration,
      save_image:     saveImage,
    };
    if (billNumber)    body.bill_number    = billNumber;
    if (storeLabel)    body.store_label    = storeLabel;
    if (phoneNumber)   body.phone_number   = phoneNumber;
    if (terminalLabel) body.terminal_label = terminalLabel;

    return this._request('POST', '/qr', body);
  }

  /** GET /payments/{md5}/status → 'PAID' | 'UNPAID' */
  async getPaymentStatus(md5) {
    const data = await this._request('GET', `/payments/${md5}/status`);
    return data?.status ?? 'UNPAID';
  }

  /** GET /payments/{md5} → full payment object or null */
  async getPayment(md5) {
    const data = await this._request('GET', `/payments/${md5}`);
    return data?.payment ?? null;
  }

  /**
   * Poll status every `intervalMs` ms for up to `maxAttempts` tries.
   * Returns true when PAID, false on timeout.
   *
   * @param {string}   md5
   * @param {object}   [opts]
   * @param {number}   [opts.intervalMs]
   * @param {number}   [opts.maxAttempts]
   * @param {Function} [opts.onAttempt]   (attempt, status) => void
   */
  async pollUntilPaid(md5, { intervalMs = 5_000, maxAttempts = 12, onAttempt } = {}) {
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

    for (let i = 1; i <= maxAttempts; i++) {
      const status = await this.getPaymentStatus(md5);
      if (onAttempt) onAttempt(i, status);
      if (status === 'PAID') return true;
      if (i < maxAttempts) await sleep(intervalMs);
    }
    return false;
  }
}
