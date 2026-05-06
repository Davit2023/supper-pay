// 03_poll_status.js — Poll payment status until PAID or timeout.
//
// Usage:
//   API_KEY=your_key node 03_poll_status.js <md5>
import { BakongClient, BakongAPIError } from './bakong_client.js';

const apiKey = process.env.API_KEY ?? '';
const md5    = process.argv[2] ?? '';

if (!apiKey) { console.error('ERROR: set the API_KEY environment variable.'); process.exit(1); }
if (!md5)    { console.error('Usage: API_KEY=... node 03_poll_status.js <md5>'); process.exit(1); }

const client = new BakongClient({
  apiKey,
  baseUrl: process.env.BASE_URL ?? 'http://127.0.0.1:5000/api/v1',
});

console.log(`→ Polling status for md5: ${md5}`);
console.log('  (every 5 s, max 12 attempts = 60 s)\n');

try {
  const paid = await client.pollUntilPaid(md5, {
    intervalMs:  5_000,
    maxAttempts: 12,
    onAttempt: (attempt, status) => {
      const mark = status === 'PAID' ? '✓' : '·';
      console.log(`  ${mark} [${String(attempt).padStart(2)}/12] ${status}`);
    },
  });

  console.log();
  if (paid) {
    console.log('✓ Payment confirmed as PAID.');
  } else {
    console.log('✗ Payment not confirmed within timeout.');
    process.exit(1);
  }
} catch (err) {
  if (err instanceof BakongAPIError) {
    console.error(`\n✗ API error (${err.statusCode}): ${err.message}`);
  } else {
    console.error('\n✗ Unexpected error:', err.message);
  }
  process.exit(1);
}
