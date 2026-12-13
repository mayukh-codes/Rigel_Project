<?php
declare(strict_types=1);

// Load .env from project root if present (without overriding real env vars)
(function () {
    $envFile = dirname(__DIR__) . '/.env';
    if (!is_file($envFile)) return;
    $lines = file($envFile, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
    if (!$lines) return;
    foreach ($lines as $line) {
        $line = trim($line);
        if ($line === '' || str_starts_with($line, '#') || !str_contains($line, '=')) continue;
        [$k, $v] = explode('=', $line, 2);
        $k = trim($k);
        $v = trim($v, " \t\n\r\0\x0B\"'");
        if ($k !== '' && getenv($k) === false) {
            putenv("$k=$v");
            $_ENV[$k] = $v;
        }
    }
})();

header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: strict-origin-when-cross-origin');
header('X-Frame-Options: DENY');

function maa_log_error(string $message): void {
    $logDir = dirname(__DIR__) . '/logs';
    if (!is_dir($logDir)) {
        @mkdir($logDir, 0750, true);
    }
    $line = '[' . gmdate('Y-m-d\TH:i:s\Z') . '] ' . $message . PHP_EOL;
    @file_put_contents($logDir . '/app.log', $line, FILE_APPEND | LOCK_EX);
}

function maa_json_response(int $status, $payload, array $extraHeaders = []): void {
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    foreach ($extraHeaders as $k => $v) {
        header("$k: $v");
    }
    echo json_encode($payload, JSON_UNESCAPED_UNICODE);
    exit;
}

function maa_require_method(string $method): void {
    if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== $method) {
        maa_json_response(405, ['error' => 'Method not allowed'], ['Allow' => $method]);
    }
}

function maa_read_json_body(int $maxBytes = 16384): array {
    $contentLength = (int)($_SERVER['CONTENT_LENGTH'] ?? 0);
    if ($contentLength > $maxBytes) {
        maa_json_response(413, ['error' => 'Payload too large']);
    }
    $raw = file_get_contents('php://input', false, null, 0, $maxBytes + 1);
    if ($raw === false) {
        maa_json_response(400, ['error' => 'Unable to read request body']);
    }
    if (strlen($raw) > $maxBytes) {
        maa_json_response(413, ['error' => 'Payload too large']);
    }
    if (trim($raw) === '') {
        return [];
    }
    $decoded = json_decode($raw, true);
    if (json_last_error() !== JSON_ERROR_NONE || !is_array($decoded)) {
        maa_json_response(400, ['error' => 'Invalid JSON body']);
    }
    return $decoded;
}

function maa_data_path(string $filename): string {
    return dirname(__DIR__) . '/data/' . $filename;
}

function maa_read_json_file(string $filename, $default = []) {
    $path = maa_data_path($filename);
    if (!file_exists($path)) {
        return $default;
    }
    $fp = @fopen($path, 'rb');
    if (!$fp) {
        maa_log_error("Failed to open $filename for reading");
        maa_json_response(500, ['error' => 'Storage read error']);
    }
    flock($fp, LOCK_SH);
    $raw = stream_get_contents($fp);
    flock($fp, LOCK_UN);
    fclose($fp);

    if ($raw === false || trim($raw) === '') {
        return $default;
    }
    $data = json_decode($raw, true);
    if (json_last_error() !== JSON_ERROR_NONE || !is_array($data)) {
        maa_log_error("Corrupted JSON in $filename: " . json_last_error_msg());
        maa_json_response(500, ['error' => 'Storage corruption detected']);
    }
    return $data;
}

function maa_with_json_file(string $filename, callable $callback, $default = []) {
    $path = maa_data_path($filename);
    $dir = dirname($path);
    if (!is_dir($dir)) {
        mkdir($dir, 0750, true);
    }
    $lockPath = $path . '.lock';
    $lockFp = fopen($lockPath, 'c+');
    if (!$lockFp || !flock($lockFp, LOCK_EX)) {
        maa_log_error("Failed to acquire lock for $filename");
        maa_json_response(500, ['error' => 'Storage lock error']);
    }

    try {
        $data = $default;
        if (file_exists($path)) {
            $raw = file_get_contents($path);
            if ($raw !== false && trim($raw) !== '') {
                $decoded = json_decode($raw, true);
                if (json_last_error() !== JSON_ERROR_NONE || !is_array($decoded)) {
                    maa_log_error("Corrupted JSON in $filename during write: " . json_last_error_msg());
                    maa_json_response(500, ['error' => 'Storage corruption detected']);
                }
                $data = $decoded;
            }
        }

        $result = $callback($data);
        $newData = $result['data'];
        $ret = $result['return'] ?? null;

        $encoded = json_encode($newData, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
        if ($encoded === false) {
            maa_log_error("JSON encode error for $filename");
            maa_json_response(500, ['error' => 'Storage encode error']);
        }

        $tmp = $path . '.tmp.' . bin2hex(random_bytes(4));
        if (file_put_contents($tmp, $encoded, LOCK_EX) === false || !rename($tmp, $path)) {
            @unlink($tmp);
            maa_log_error("Atomic write failed for $filename");
            maa_json_response(500, ['error' => 'Storage write error']);
        }

        return $ret;
    } finally {
        flock($lockFp, LOCK_UN);
        fclose($lockFp);
    }
}

function maa_client_ip(): string {
    return $_SERVER['REMOTE_ADDR'] ?? '0.0.0.0';
}

function maa_check_rate_limit(string $bucket, int $maxHits, int $windowSeconds): void {
    $ip = maa_client_ip();
    $now = time();
    $allowed = maa_with_json_file('rate_limits.json', function ($limits) use ($bucket, $ip, $now, $maxHits, $windowSeconds) {
        $key = "$bucket:$ip";
        $hits = array_values(array_filter($limits[$key] ?? [], fn($ts) => ($now - (int)$ts) < $windowSeconds));
        if (count($hits) >= $maxHits) {
            $limits[$key] = $hits;
            return ['data' => $limits, 'return' => false];
        }
        $hits[] = $now;
        $limits[$key] = $hits;
        return ['data' => $limits, 'return' => true];
    }, []);

    if (!$allowed) {
        maa_json_response(429, ['error' => 'Too many requests. Please try again later.'], ['Retry-After' => (string)$windowSeconds]);
    }
}
