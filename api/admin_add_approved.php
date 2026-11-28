<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    echo json_encode(['error' => 'Method not allowed']);
    exit;
}

$body = json_decode(file_get_contents('php://input'), true) ?: [];
$name = trim((string)($body['name'] ?? ''));
$text = trim((string)($body['text'] ?? ''));

if ($name === '' || $text === '') {
    http_response_code(400);
    echo json_encode(['error' => 'Name and text are required']);
    exit;
}

$file = __DIR__ . '/../data/stories.json';
$stories = file_exists($file) ? (json_decode(file_get_contents($file), true) ?: []) : [];

$maxId = 0;
foreach ($stories as $s) {
    $id = (int)($s['id'] ?? 0);
    if ($id > $maxId) $maxId = $id;
}

$story = [
    'id' => $maxId + 1,
    'name' => $name,
    'text' => $text,
    'timestamp' => gmdate('Y-m-d\TH:i:s\Z'),
    'status' => 'approved',
];

array_unshift($stories, $story);
file_put_contents($file, json_encode($stories, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE), LOCK_EX);

echo json_encode(['success' => true, 'story' => $story], JSON_UNESCAPED_UNICODE);
