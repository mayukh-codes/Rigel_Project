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

maa_check_rate_limit('submit_form', 5, 3600);

$formType = trim((string)($body['type'] ?? 'general'));
$name = trim((string)($body['name'] ?? ''));
$email = trim((string)($body['email'] ?? ''));
$details = trim((string)($body['details'] ?? ''));

if ($name === '' || $email === '' || !filter_var($email, FILTER_VALIDATE_EMAIL)) {
    maa_json_response(400, ['error' => 'Valid name and email are required']);
}
if (mb_strlen($name) > 80 || mb_strlen($details) > 3000 || mb_strlen($formType) > 80) {
    maa_json_response(413, ['error' => 'Input exceeds allowed character limits']);
}

$entry = maa_with_json_file('form_submissions.json', function ($subs) use ($formType, $name, $email, $details) {
    $nextId = 1;
    foreach ($subs as $s) {
        $id = (int)($s['id'] ?? 0);
        if ($id >= $nextId) $nextId = $id + 1;
    }
    $item = [
        'id' => $nextId,
        'type' => $formType,
        'name' => $name,
        'email' => $email,
        'details' => $details,
        'timestamp' => gmdate('Y-m-d\TH:i:s\Z'),
    ];
    array_unshift($subs, $item);
    return ['data' => $subs, 'return' => $item];
}, []);

maa_json_response(200, ['success' => true, 'submission' => $entry]);
