<?php
declare(strict_types=1);

require_once __DIR__ . '/_bootstrap.php';
maa_require_method('POST');

$body = maa_read_json_body(16384);

// Honeypot & minimum time-to-submit spam check
if (trim((string)($body['website'] ?? '')) !== '') {
    maa_json_response(400, ['error' => 'Invalid submission']);
}
$formTs = (int)($body['_form_ts'] ?? 0);
if ($formTs > 0 && (time() * 1000 - $formTs) < 2000) {
    maa_json_response(429, ['error' => 'Please take a moment before submitting.']);
}

maa_check_rate_limit('add_story', 3, 3600);

$name = trim((string)($body['name'] ?? ''));
$text = trim((string)($body['text'] ?? ''));
$consent = (bool)($body['consent'] ?? false);
$ageConsent = (bool)($body['ageConsent'] ?? false);

if ($name === '') {
    $name = 'Anonymous';
}
if ($text === '') {
    maa_json_response(400, ['error' => 'Story text is required']);
}
if (!$consent || !$ageConsent) {
    maa_json_response(400, ['error' => 'Privacy consent and age/guardian confirmation are required']);
}
if (mb_strlen($name) > 80 || mb_strlen($text) > 3000) {
    maa_json_response(413, ['error' => 'Name (max 80) or story (max 3000) exceeds length limits']);
}

$story = maa_with_json_file('stories.json', function ($stories) use ($name, $text) {
    $maxId = 0;
    foreach ($stories as $s) {
        $id = (int)($s['id'] ?? 0);
        if ($id > $maxId) $maxId = $id;
    }
    $item = [
        'id' => $maxId + 1,
        'name' => $name,
        'text' => $text,
        'timestamp' => gmdate('Y-m-d\TH:i:s\Z'),
        'status' => 'pending',
    ];
    array_unshift($stories, $item);
    return ['data' => $stories, 'return' => $item];
}, []);

maa_json_response(200, [
    'success' => true,
    'story' => [
        'id' => $story['id'],
        'name' => $story['name'],
        'text' => $story['text'],
        'timestamp' => $story['timestamp'],
    ],
]);
