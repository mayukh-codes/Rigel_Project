<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    echo json_encode(['error' => 'Method not allowed']);
    exit;
}

$body = json_decode(file_get_contents('php://input'), true) ?: [];
$id = $body['id'] ?? null;
$action = $body['action'] ?? null;

if ($id === null || !in_array($action, ['approve', 'reject', 'delete'], true)) {
    http_response_code(400);
    echo json_encode(['error' => 'Invalid id or action']);
    exit;
}

$file = __DIR__ . '/../data/stories.json';
$stories = file_exists($file) ? (json_decode(file_get_contents($file), true) ?: []) : [];

if ($action === 'approve') {
    foreach ($stories as &$s) {
        if ((string)($s['id'] ?? '') === (string)$id) {
            $s['status'] = 'approved';
            break;
        }
    }
    unset($s);
} else {
    $stories = array_values(array_filter($stories, function ($s) use ($id) {
        return (string)($s['id'] ?? '') !== (string)$id;
    }));
}

file_put_contents($file, json_encode($stories, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE), LOCK_EX);
echo json_encode(['success' => true]);
