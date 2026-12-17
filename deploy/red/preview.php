<?php
declare(strict_types=1);

// Apache authenticates the visitor. No page is embedded in the public directory.
ini_set('display_errors', '0');
if (($_SERVER['OMA_RED_GATE'] ?? '') !== 'active'
    || ($_SERVER['REMOTE_USER'] ?? '') === ''
    || !in_array($_SERVER['REQUEST_METHOD'] ?? '', ['GET', 'HEAD'], true)) {
    http_response_code(403);
    exit;
}
$directory = dirname(__DIR__, 2) . '/red-private';
$file = $directory . '/preview.html';
// Validate and serve one handle even when a new release is renamed into place.
$stream = realpath($file) === $file && is_file($file) ? fopen($file, 'rb') : false;
$hash = hash_init('sha256');
if (!$stream || !hash_update_stream($hash, $stream)
    || hash_final($hash) !== '__PREVIEW_SHA256__' || !rewind($stream)) {
    http_response_code(503);
    exit;
}
header('Content-Type: text/html; charset=UTF-8');
if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    fpassthru($stream);
}
fclose($stream);
