<?php
declare(strict_types=1);

require_once __DIR__ . '/_auth.php';
maa_require_method('POST');
maa_require_admin();
maa_verify_csrf();

$body = maa_read_json_body(4096);
$id = $body['id'] ?? null;
$action = $body['action'] ?? null;

if ($id === null || !in_array($action, ['approve', 'reject', 'delete'], true)) {
    maa_json_response(400, ['error' => 'Invalid id or action']);
}

$found = maa_with_json_file('stories.json', function ($stories) use ($id, $action) {
    $matched = false;
    if ($action === 'approve') {
        foreach ($stories as &$s) {
            if ((string)($s['id'] ?? '') === (string)$id) {
                $s['status'] = 'approved';
                $matched = true;
                break;
            }
        }
        unset($s);
    } else {
        $filtered = [];
        foreach ($stories as $s) {
            if ((string)($s['id'] ?? '') === (string)$id) {
                $matched = true;
                continue;
            }
            $filtered[] = $s;
        }
        $stories = $filtered;
    }
    return ['data' => $stories, 'return' => $matched];
}, []);

if (!$found) {
    maa_json_response(404, ['error' => 'Story not found']);
}

maa_json_response(200, ['success' => true]);
