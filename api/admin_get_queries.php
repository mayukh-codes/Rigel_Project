<?php
declare(strict_types=1);

require_once __DIR__ . '/_auth.php';
maa_require_method('GET');
maa_require_admin();

$queries = maa_read_json_file('failed_queries.json', []);
maa_json_response(200, $queries);
