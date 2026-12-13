<?php
declare(strict_types=1);

require_once __DIR__ . '/_auth.php';
maa_require_method('GET');
maa_require_admin();

$status = (string)($_GET['status'] ?? 'pending');
if (!in_array($status, ['pending', 'approved'], true)) {
    maa_json_response(400, ['error' => 'Invalid status filter']);
}

$stories = maa_read_json_file('stories.json', []);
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

maa_json_response(200, $filtered);
