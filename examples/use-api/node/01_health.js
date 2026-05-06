// 01_health.js — Verify the service is reachable.
import { BakongClient, BakongAPIError } from './bakong_client.js';

const client = new BakongClient({
  apiKey:  '',
  baseUrl: process.env.BASE_URL ?? 'http://127.0.0.1:5000/api/v1',
});

try {
  const result = await client.health();
  console.log('✓ Service is healthy:', result);
} catch (err) {
  if (err instanceof BakongAPIError) {
    console.error(`✗ API error (${err.statusCode}): ${err.message}`);
  } else {
    console.error('✗ Could not reach service:', err.message);
  }
  process.exit(1);
}
