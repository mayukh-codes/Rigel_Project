<?php
declare(strict_types=1);

require_once __DIR__ . '/_auth.php';
maa_require_method('POST');

$ip = maa_client_ip();
$now = time();
$window = 300;
$maxAttempts = 5;

$attempts = maa_with_json_file('login_attempts.json', function ($data) use ($ip, $now, $window) {
    $list = array_values(array_filter($data[$ip] ?? [], fn($ts) => ($now - (int)$ts) < $window));
    $data[$ip] = $list;
    return ['data' => $data, 'return' => $list];
}, []);

if (count($attempts) >= $maxAttempts) {
    maa_log_error("Admin login rate-limited for IP $ip");
    maa_json_response(
        429,
        ['error' => 'Too many failed login attempts. Please try again in 5 minutes.'],
        ['Retry-After' => (string)$window]
    );
}

$body = maa_read_json_body();
$password = (string)($body['password'] ?? '');

$hash = getenv('MAA_ADMIN_PASSWORD_HASH') ?: '';
if ($hash === '') {
    $plain = getenv('MAA_ADMIN_PASSWORD') ?: '';
    if ($plain !== '') {
        $hash = password_hash($plain, PASSWORD_BCRYPT);
    }
}

if ($hash === '') {
    maa_log_error('Admin password not configured on server');
    maa_json_response(500, ['error' => 'Admin authentication is not configured on this server.']);
}

if (password_verify($password, $hash)) {
    maa_with_json_file('login_attempts.json', function ($data) use ($ip) {
        unset($data[$ip]);
        return ['data' => $data, 'return' => true];
    }, []);
    session_regenerate_id(true);
    $_SESSION['admin'] = true;
    $csrf = maa_csrf_token();
    maa_json_response(200, ['authenticated' => true, 'csrfToken' => $csrf]);
}

$remaining = maa_with_json_file('login_attempts.json', function ($data) use ($ip, $now, $window, $maxAttempts) {
    $list = array_values(array_filter($data[$ip] ?? [], fn($ts) => ($now - (int)$ts) < $window));
    $list[] = $now;
    $data[$ip] = $list;
    return ['data' => $data, 'return' => max(0, $maxAttempts - count($list))];
}, []);

maa_json_response(401, ['error' => "Incorrect password. $remaining attempts remaining."]);
