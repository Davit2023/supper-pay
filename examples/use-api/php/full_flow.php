<?php
// full_flow.php — End-to-end: create QR → poll until PAID → fetch details.
//
// Usage:
//   API_KEY=your_key php full_flow.php
declare(strict_types=1);
require_once __DIR__ . '/BakongClient.php';

$apiKey  = getenv('API_KEY')  ?: '';
$baseUrl = getenv('BASE_URL') ?: 'http://127.0.0.1:5000/api/v1';

if ($apiKey === '') {
    echo 'ERROR: set the API_KEY environment variable.' . PHP_EOL;
    exit(1);
}

$client = new BakongClient($apiKey, $baseUrl);

// ── Step 1: Create QR ─────────────────────────────────────────────────────
echo '══ Step 1 — Create KHQR ════════════════════════════════════════════' . PHP_EOL;
try {
    $qrData = $client->createQr([
        'bankAccount'  => '000123456789',
        'merchantName' => 'PHP Full Flow Demo',
        'merchantCity' => 'Phnom Penh',
        'amount'       => 0.01,
        'currency'     => 'USD',
        'billNumber'   => 'DEMO-' . time(),
        'storeLabel'   => 'PHP SDK Demo',
        'expiration'   => 1,
        'saveImage'    => true,
    ]);
} catch (BakongAPIException $e) {
    echo "✗ Failed to create QR ({$e->getStatusCode()}): {$e->getMessage()}" . PHP_EOL;
    exit(1);
}

$md5      = $qrData['md5'];
$deeplink = $qrData['deeplink'] ?? 'N/A';
echo '  qr       : ' . substr($qrData['qr'], 0, 60) . '…' . PHP_EOL;
echo "  md5      : {$md5}" . PHP_EOL;
echo "  deeplink : {$deeplink}" . PHP_EOL . PHP_EOL;

// ── Step 2: Poll status ───────────────────────────────────────────────────
echo '══ Step 2 — Poll payment status ════════════════════════════════════' . PHP_EOL;
echo '  Polling every 5 s (max 12 × = 60 s)…' . PHP_EOL . PHP_EOL;

try {
    $paid = $client->pollUntilPaid(
        $md5,
        intervalSecs: 5,
        maxAttempts:  12,
        onAttempt: function (int $attempt, string $status): void {
            $mark = $status === 'PAID' ? '✓' : '·';
            printf("  %s [%2d/12] %s\n", $mark, $attempt, $status);
        },
    );
} catch (BakongAPIException $e) {
    echo PHP_EOL . "✗ Polling error ({$e->getStatusCode()}): {$e->getMessage()}" . PHP_EOL;
    exit(1);
}

echo PHP_EOL;
if (!$paid) {
    echo '✗ Payment not confirmed within 60 s. Exiting.' . PHP_EOL;
    exit(1);
}
echo '✓ Payment confirmed as PAID!' . PHP_EOL . PHP_EOL;

// ── Step 3: Fetch full payment object ─────────────────────────────────────
echo '══ Step 3 — Retrieve payment details ═══════════════════════════════' . PHP_EOL;
try {
    $payment = $client->getPayment($md5);
    if ($payment !== null) {
        echo json_encode($payment, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE) . PHP_EOL;
    } else {
        echo '  (No detailed payment data returned by Bakong.)' . PHP_EOL;
    }
} catch (BakongAPIException $e) {
    echo "✗ Could not fetch payment ({$e->getStatusCode()}): {$e->getMessage()}" . PHP_EOL;
}

echo PHP_EOL . '══ Done ════════════════════════════════════════════════════════════' . PHP_EOL;
