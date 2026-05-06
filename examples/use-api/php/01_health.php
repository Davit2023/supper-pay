<?php
// 01_health.php — Verify the Bakong Pay service is reachable.
declare(strict_types=1);
require_once __DIR__ . '/BakongClient.php';

$baseUrl = getenv('BASE_URL') ?: 'http://127.0.0.1:5000/api/v1';

// Health check requires no API key.
$client = new BakongClient('', $baseUrl);

try {
    $result = $client->health();
    echo '✓ Service is healthy: ' . json_encode($result) . PHP_EOL;
} catch (BakongAPIException $e) {
    echo "✗ API error ({$e->getStatusCode()}): {$e->getMessage()}" . PHP_EOL;
    exit(1);
} catch (Exception $e) {
    echo '✗ Could not reach service: ' . $e->getMessage() . PHP_EOL;
    exit(1);
}
