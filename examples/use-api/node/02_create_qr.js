// 02_create_qr.js — Generate a KHQR payment QR code.
//
// Usage:
//   API_KEY=your_key node 02_create_qr.js
import { BakongClient, BakongAPIError } from './bakong_client.js';

const apiKey = process.env.API_KEY ?? '';
if (!apiKey) { console.error('ERROR: set the API_KEY environment variable.'); process.exit(1); }

const client = new BakongClient({
  apiKey,
  baseUrl: process.env.BASE_URL ?? 'http://127.0.0.1:5000/api/v1',
});

try {
  const result = await client.createQr({
    bankAccount:  '000123456789',
    merchantName: 'Node.js Demo Shop',
    merchantCity: 'Phnom Penh',
    amount:       1.50,
    currency:     'USD',
    billNumber:   'JS-INV-001',
    storeLabel:   'Online Store',
    expiration:   2,
    saveImage:    true,
  });

  console.log('✓ QR created successfully');
  console.log(`  qr         : ${result.qr.slice(0, 40)}…`);
  console.log(`  md5        : ${result.md5}`);
  console.log(`  deeplink   : ${result.deeplink ?? 'N/A'}`);
  console.log(`  image_path : ${result.image_path ?? 'N/A'}`);
  console.log();
  console.log(`→ Use md5 '${result.md5}' in the poll scripts.`);
} catch (err) {
  if (err instanceof BakongAPIError) {
    console.error(`✗ API error (${err.statusCode}): ${err.message}`);
  } else {
    console.error('✗ Unexpected error:', err.message);
  }
  process.exit(1);
}
