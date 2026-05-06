// full_flow.js — End-to-end: create QR → poll until PAID → fetch details.
//
// Usage:
//   API_KEY=your_key node full_flow.js
import { BakongClient, BakongAPIError } from './bakong_client.js';

const apiKey = process.env.API_KEY ?? '';
if (!apiKey) { console.error('ERROR: set the API_KEY environment variable.'); process.exit(1); }

const client = new BakongClient({
  apiKey,
  baseUrl: process.env.BASE_URL ?? 'http://127.0.0.1:5000/api/v1',
});

// ── Step 1: Create QR ─────────────────────────────────────────────────────
console.log('══ Step 1 — Create KHQR ════════════════════════════════════════');
let qrData;
try {
  qrData = await client.createQr({
    bankAccount:  '000123456789',
    merchantName: 'Full Flow Demo',
    merchantCity: 'Phnom Penh',
    amount:       0.01,
    currency:     'USD',
    billNumber:   `DEMO-${Date.now()}`,
    storeLabel:   'Node.js SDK Demo',
    expiration:   1,
    saveImage:    true,
  });
} catch (err) {
  console.error('✗ Failed to create QR:', err.message);
  process.exit(1);
}

const { md5, deeplink } = qrData;
console.log(`  qr       : ${qrData.qr.slice(0, 60)}…`);
console.log(`  md5      : ${md5}`);
console.log(`  deeplink : ${deeplink ?? 'N/A'}`);
console.log();

// ── Step 2: Poll status ───────────────────────────────────────────────────
console.log('══ Step 2 — Poll payment status ════════════════════════════════');
console.log('  Polling every 5 s (max 12 × = 60 s)…\n');

let paid = false;
try {
  paid = await client.pollUntilPaid(md5, {
    intervalMs:  5_000,
    maxAttempts: 12,
    onAttempt: (attempt, status) => {
      const mark = status === 'PAID' ? '✓' : '·';
      console.log(`  ${mark} [${String(attempt).padStart(2)}/12] ${status}`);
    },
  });
} catch (err) {
  console.error('\n✗ Polling error:', err.message);
  process.exit(1);
}

console.log();
if (!paid) {
  console.log('✗ Payment not confirmed within 60 s. Exiting.');
  process.exit(1);
}
console.log('✓ Payment confirmed as PAID!\n');

// ── Step 3: Fetch full payment object ─────────────────────────────────────
console.log('══ Step 3 — Retrieve payment details ═══════════════════════════');
try {
  const payment = await client.getPayment(md5);
  if (payment) {
    console.log(JSON.stringify(payment, null, 2));
  } else {
    console.log('  (No detailed payment data returned by Bakong.)');
  }
} catch (err) {
  console.error('✗ Could not fetch payment:', err.message);
}

console.log('\n══ Done ════════════════════════════════════════════════════════');
