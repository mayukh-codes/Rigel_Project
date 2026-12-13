<?php
declare(strict_types=1);

require_once __DIR__ . '/_auth.php';
maa_require_method('POST');
maa_require_admin();
maa_verify_csrf();

$body = maa_read_json_body(16384);
$name = trim((string)($body['name'] ?? ''));
$text = trim((string)($body['text'] ?? ''));

if ($name === '' || $text === '') {
    maa_json_response(400, ['error' => 'Name and text are required']);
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
        'status' => 'approved',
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
