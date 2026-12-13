<?php
declare(strict_types=1);

require_once __DIR__ . '/_bootstrap.php';
maa_require_method('GET');

$stories = maa_read_json_file('stories.json', []);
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

maa_json_response(200, $approved);
