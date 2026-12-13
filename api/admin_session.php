<?php
declare(strict_types=1);

require_once __DIR__ . '/_auth.php';
maa_require_method('GET');

$authed = maa_is_admin();
maa_json_response(200, [
    'authenticated' => $authed,
    'csrfToken' => $authed ? maa_csrf_token() : null,
]);
