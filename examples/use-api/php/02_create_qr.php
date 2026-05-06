<?php
// 02_create_qr.php — Generate a KHQR payment QR code.
//
// Usage:
//   API_KEY=your_key php 02_create_qr.php
declare(strict_types=1);
require_once __DIR__ . '/BakongClient.php';

$apiKey  = getenv('API_KEY')  ?: '';
$baseUrl = getenv('BASE_URL') ?: 'http://127.0.0.1:5000/api/v1';

if ($apiKey === '') {
    echo 'ERROR: set the API_KEY environment variable.' . PHP_EOL;
    exit(1);
}

$client = new BakongClient($apiKey, $baseUrl);

try {
    $result = $client->createQr([
        'bankAccount'  => '000123456789',
        'merchantName' => 'PHP Demo Shop',
        'merchantCity' => 'Phnom Penh',
        'amount'       => 1.50,
        'currency'     => 'USD',
        'billNumber'   => 'PHP-INV-001',
        'storeLabel'   => 'Online Store',
        'expiration'   => 2,
        'saveImage'    => true,
    ]);
} catch (BakongAPIException $e) {
    echo "✗ API error ({$e->getStatusCode()}): {$e->getMessage()}" . PHP_EOL;
    exit(1);
}

echo '✓ QR created successfully' . PHP_EOL;
echo '  qr         : ' . substr($result['qr'], 0, 40) . '…' . PHP_EOL;
echo '  md5        : ' . $result['md5'] . PHP_EOL;
echo '  deeplink   : ' . ($result['deeplink'] ?? 'N/A') . PHP_EOL;
echo '  image_path : ' . ($result['image_path'] ?? 'N/A') . PHP_EOL;
echo PHP_EOL;
echo "→ Use md5 '{$result['md5']}' in the poll scripts." . PHP_EOL;
