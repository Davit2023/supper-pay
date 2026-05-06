// 04_get_payment.js — Retrieve the full payment object from Bakong.
//
// Usage:
//   API_KEY=your_key node 04_get_payment.js <md5>
import { BakongClient, BakongAPIError } from './bakong_client.js';

const apiKey = process.env.API_KEY ?? '';
const md5    = process.argv[2] ?? '';

if (!apiKey) { console.error('ERROR: set the API_KEY environment variable.'); process.exit(1); }
if (!md5)    { console.error('Usage: API_KEY=... node 04_get_payment.js <md5>'); process.exit(1); }

const client = new BakongClient({
  apiKey,
  baseUrl: process.env.BASE_URL ?? 'http://127.0.0.1:5000/api/v1',
});

try {
  const payment = await client.getPayment(md5);
  if (payment === null) {
    console.log('→ No payment data available yet (transaction not found in Bakong).');
  } else {
    console.log('✓ Payment object:');
    console.log(JSON.stringify(payment, null, 2));
  }
} catch (err) {
  if (err instanceof BakongAPIError) {
    console.error(`✗ API error (${err.statusCode}): ${err.message}`);
  } else {
    console.error('✗ Unexpected error:', err.message);
  }
  process.exit(1);
}
