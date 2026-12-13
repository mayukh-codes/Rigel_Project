<?php
declare(strict_types=1);

require_once __DIR__ . '/_bootstrap.php';

$isHttps = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off')
    || (($_SERVER['SERVER_PORT'] ?? '') === '443');

if (session_status() === PHP_SESSION_NONE) {
    session_set_cookie_params([
        'lifetime' => 3600,
        'path' => '/',
        'secure' => $isHttps,
        'httponly' => true,
        'samesite' => 'Strict',
    ]);
    session_start();
}

function maa_is_admin(): bool {
    return isset($_SESSION['admin']) && $_SESSION['admin'] === true;
}

function maa_csrf_token(): string {
    if (empty($_SESSION['csrf_token'])) {
        $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
    }
    return $_SESSION['csrf_token'];
}

function maa_require_admin(): void {
    if (!maa_is_admin()) {
        maa_json_response(401, ['error' => 'Unauthorized']);
    }
}

function maa_verify_csrf(): void {
    $sent = $_SERVER['HTTP_X_CSRF_TOKEN'] ?? '';
    $expected = $_SESSION['csrf_token'] ?? '';
    if ($expected === '' || !hash_equals($expected, (string)$sent)) {
        maa_json_response(403, ['error' => 'Invalid CSRF token']);
    }
}
