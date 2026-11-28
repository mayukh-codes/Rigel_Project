<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

$status = $_GET['status'] ?? 'pending';
$file = __DIR__ . '/../data/stories.json';
if (!file_exists($file)) {
    echo json_encode([]);
    exit;
}

$stories = json_decode(file_get_contents($file), true) ?: [];
$filtered = [];
foreach ($stories as $s) {
    if (($s['status'] ?? 'approved') === $status) {
        $filtered[] = [
            'id' => $s['id'],
            'name' => $s['name'],
            'text' => $s['text'],
            'timestamp' => $s['timestamp'],
        ];
    }
}

echo json_encode($filtered, JSON_UNESCAPED_UNICODE);
