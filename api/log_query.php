<?php
declare(strict_types=1);

require_once __DIR__ . '/_bootstrap.php';
maa_require_method('POST');

$body = maa_read_json_body(4096);
$text = trim((string)($body['text'] ?? ''));
$reason = trim((string)($body['reason'] ?? 'fallback'));

if ($text === '' || mb_strlen($text) > 500) {
    maa_json_response(400, ['error' => 'Valid query text required']);
}
if (!in_array($reason, ['fallback', 'downvote'], true)) {
    $reason = 'fallback';
}

maa_check_rate_limit('log_query', 30, 3600);

maa_with_json_file('failed_queries.json', function ($queries) use ($text, $reason) {
    foreach ($queries as $q) {
        if (($q['text'] ?? '') === $text && ($q['reason'] ?? '') === $reason) {
            return ['data' => $queries, 'return' => true];
        }
    }
    array_unshift($queries, [
        'text' => $text,
        'reason' => $reason,
        'timestamp' => gmdate('Y-m-d\TH:i:s\Z'),
    ]);
    return ['data' => array_slice($queries, 0, 200), 'return' => true];
}, []);

maa_json_response(200, ['success' => true]);
