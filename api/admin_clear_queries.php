<?php
declare(strict_types=1);

require_once __DIR__ . '/_auth.php';
maa_require_method('POST');
maa_require_admin();
maa_verify_csrf();

maa_with_json_file('failed_queries.json', function () {
    return ['data' => [], 'return' => true];
}, []);

maa_json_response(200, ['success' => true]);
