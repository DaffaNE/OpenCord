<?php
/**
 * PHP entry point for hosts that run PHP.
 *
 * GitHub Pages serves static files only and does not execute PHP, so the
 * published site uses index.html. This file keeps the same page available on
 * PHP-capable hosting without duplicating the markup.
 */

declare(strict_types=1);

$page = __DIR__ . DIRECTORY_SEPARATOR . 'index.html';

if (!is_readable($page)) {
    http_response_code(500);
    header('Content-Type: text/plain; charset=utf-8');
    echo "index.html is missing\n";
    exit;
}

header('Content-Type: text/html; charset=utf-8');
header('X-Content-Type-Options: nosniff');
readfile($page);
