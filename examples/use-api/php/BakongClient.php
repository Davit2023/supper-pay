<?php
/**
 * BakongClient.php — Reusable PHP client for the Bakong Pay REST API.
 *
 * Requirements: PHP >= 8.1, ext-curl, ext-json
 *
 * Usage:
 *   require_once 'BakongClient.php';
 *   $client = new BakongClient('your_api_key');
 *   $qr = $client->createQr(['bankAccount' => '000123456', 'amount' => 1.50]);
 *   echo $qr['md5'];
 */

declare(strict_types=1);

class BakongAPIException extends RuntimeException
{
    public function __construct(string $message, private readonly int $statusCode = 0, int $code = 0, ?\Throwable $previous = null)
    {
        parent::__construct($message, $code, $previous);
    }

    public function getStatusCode(): int
    {
        return $this->statusCode;
    }
}

class BakongClient
{
    private string $apiKey;
    private string $baseUrl;
    private int    $timeoutSecs;

    public function __construct(
        string $apiKey,
        string $baseUrl      = 'http://127.0.0.1:5000/api/v1',
        int    $timeoutSecs  = 30,
    ) {
        $this->apiKey      = $apiKey;
        $this->baseUrl     = rtrim($baseUrl, '/');
        $this->timeoutSecs = $timeoutSecs;
    }

    // ── Low-level ─────────────────────────────────────────────────────────

    private function url(string $path): string
    {
        return $this->baseUrl . '/' . ltrim($path, '/');
    }

    /**
     * @param  array<string,mixed>|null $body
     * @return array<string,mixed>
     */
    private function request(string $method, string $path, ?array $body = null): array
    {
        $ch = curl_init();

        $headers = [
            'Accept: application/json',
            'X-API-Key: ' . $this->apiKey,
        ];

        curl_setopt_array($ch, [
            CURLOPT_URL            => $this->url($path),
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT        => $this->timeoutSecs,
            CURLOPT_CUSTOMREQUEST  => strtoupper($method),
        ]);

        if ($body !== null) {
            $json = json_encode($body, JSON_THROW_ON_ERROR);
            $headers[] = 'Content-Type: application/json';
            curl_setopt($ch, CURLOPT_POSTFIELDS, $json);
        }

        curl_setopt($ch, CURLOPT_HTTPHEADER, $headers);

        $raw = curl_exec($ch);
        if ($raw === false) {
            $error = curl_error($ch);
            curl_close($ch);
            throw new BakongAPIException('cURL error: ' . $error);
        }

        $httpCode = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);

        $data = json_decode((string) $raw, true, 512, JSON_THROW_ON_ERROR);

        if ($httpCode < 200 || $httpCode >= 300) {
            $msg = $data['error'] ?? "HTTP $httpCode";
            throw new BakongAPIException($msg, $httpCode);
        }

        if (isset($data['error'])) {
            throw new BakongAPIException((string) $data['error'], $httpCode);
        }

        return $data;
    }

    // ── Public API ────────────────────────────────────────────────────────

    /** GET /health */
    public function health(): array
    {
        return $this->request('GET', '/health');
    }

    /**
     * POST /qr — Generate a KHQR payment QR code.
     *
     * @param  array{
     *   bankAccount?:   string,
     *   merchantName?:  string,
     *   merchantCity?:  string,
     *   amount?:        float,
     *   currency?:      string,
     *   billNumber?:    string,
     *   storeLabel?:    string,
     *   phoneNumber?:   string,
     *   terminalLabel?: string,
     *   static?:        bool,
     *   expiration?:    int,
     *   saveImage?:     bool,
     * } $params
     * @return array{qr:string, md5:string, deeplink:string|null, image_path:string|null}
     */
    public function createQr(array $params = []): array
    {
        $body = [
            'bank_account'  => $params['bankAccount']   ?? '',
            'merchant_name' => $params['merchantName']  ?? '',
            'merchant_city' => $params['merchantCity']  ?? 'Phnom Penh',
            'amount'        => $params['amount']        ?? 0,
            'currency'      => $params['currency']      ?? 'USD',
            'static'        => $params['static']        ?? false,
            'expiration'    => $params['expiration']    ?? 2,
            'save_image'    => $params['saveImage']     ?? true,
        ];

        foreach (['billNumber' => 'bill_number', 'storeLabel' => 'store_label',
                  'phoneNumber' => 'phone_number', 'terminalLabel' => 'terminal_label'] as $key => $apiKey) {
            if (!empty($params[$key])) {
                $body[$apiKey] = $params[$key];
            }
        }

        return $this->request('POST', '/qr', $body);
    }

    /** GET /payments/{md5}/status → 'PAID' | 'UNPAID' */
    public function getPaymentStatus(string $md5): string
    {
        $data = $this->request('GET', "/payments/{$md5}/status");
        return (string) ($data['status'] ?? 'UNPAID');
    }

    /** GET /payments/{md5} → payment array or null */
    public function getPayment(string $md5): ?array
    {
        $data = $this->request('GET', "/payments/{$md5}");
        return $data['payment'] ?? null;
    }

    /**
     * Poll status every $intervalSecs seconds for up to $maxAttempts tries.
     * Returns true when PAID, false on timeout.
     *
     * @param  callable(int,string):void|null $onAttempt
     */
    public function pollUntilPaid(
        string $md5,
        int    $intervalSecs = 5,
        int    $maxAttempts  = 12,
        ?callable $onAttempt = null,
    ): bool {
        for ($i = 1; $i <= $maxAttempts; $i++) {
            $status = $this->getPaymentStatus($md5);
            if ($onAttempt !== null) {
                ($onAttempt)($i, $status);
            }
            if ($status === 'PAID') {
                return true;
            }
            if ($i < $maxAttempts) {
                sleep($intervalSecs);
            }
        }
        return false;
    }
}
