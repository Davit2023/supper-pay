<?php
// 03_poll_status.php — Poll payment status until PAID or timeout.
//
// Usage:
//   API_KEY=your_key php 03_poll_status.php <md5>
declare(strict_types=1);
require_once __DIR__ . '/BakongClient.php';

$apiKey  = getenv('API_KEY')  ?: '';
$baseUrl = getenv('BASE_URL') ?: 'http://127.0.0.1:5000/api/v1';
$md5     = $argv[1]           ?? '';

if ($apiKey === '') { echo 'ERROR: set the API_KEY environment variable.' . PHP_EOL; exit(1); }
if ($md5    === '') { echo 'Usage: API_KEY=... php 03_poll_status.php <md5>' . PHP_EOL; exit(1); }

$client = new BakongClient($apiKey, $baseUrl);

echo "→ Polling status for md5: {$md5}" . PHP_EOL;
echo '  (every 5 s, max 12 attempts = 60 s)' . PHP_EOL . PHP_EOL;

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
    echo PHP_EOL . "✗ API error ({$e->getStatusCode()}): {$e->getMessage()}" . PHP_EOL;
    exit(1);
}

echo PHP_EOL;
if ($paid) {
    echo '✓ Payment confirmed as PAID.' . PHP_EOL;
} else {
    echo '✗ Payment not confirmed within timeout.' . PHP_EOL;
    exit(1);
}
