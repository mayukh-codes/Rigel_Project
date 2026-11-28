<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

$file = __DIR__ . '/../data/stories.json';
if (!file_exists($file)) {
    echo json_encode([]);
    exit;
}

$stories = json_decode(file_get_contents($file), true) ?: [];
$approved = [];
foreach ($stories as $s) {
    if (($s['status'] ?? 'approved') === 'approved') {
        $approved[] = [
            'id' => $s['id'],
            'name' => $s['name'],
            'text' => $s['text'],
            'timestamp' => $s['timestamp'],
        ];
    }
}

echo json_encode($approved, JSON_UNESCAPED_UNICODE);
