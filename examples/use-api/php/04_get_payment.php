<?php
// 04_get_payment.php — Retrieve the full payment object from Bakong.
//
// Usage:
//   API_KEY=your_key php 04_get_payment.php <md5>
declare(strict_types=1);
require_once __DIR__ . '/BakongClient.php';

$apiKey  = getenv('API_KEY')  ?: '';
$baseUrl = getenv('BASE_URL') ?: 'http://127.0.0.1:5000/api/v1';
$md5     = $argv[1]           ?? '';

if ($apiKey === '') { echo 'ERROR: set the API_KEY environment variable.' . PHP_EOL; exit(1); }
if ($md5    === '') { echo 'Usage: API_KEY=... php 04_get_payment.php <md5>' . PHP_EOL; exit(1); }

$client = new BakongClient($apiKey, $baseUrl);

try {
    $payment = $client->getPayment($md5);
} catch (BakongAPIException $e) {
    echo "✗ API error ({$e->getStatusCode()}): {$e->getMessage()}" . PHP_EOL;
    exit(1);
}

if ($payment === null) {
    echo '→ No payment data available yet (transaction not found in Bakong).' . PHP_EOL;
} else {
    echo '✓ Payment object:' . PHP_EOL;
    echo json_encode($payment, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE) . PHP_EOL;
}
