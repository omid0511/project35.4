<?php
// ############ تنظیمات ############
// ✅ مسیرهای زیر با آدرس سرور شما آپدیت شد
define('APP_FILE_PATH', '/home/madrese2/deu.verify724.com/updates/app.exe');
define('DRIVER_FILE_PATH', '/home/madrese2/deu.verify724.com/updates/chromedriver.exe');
define('SECRET_DOWNLOAD_KEY', 'lIIAFr191834VbJVcdo3sajFnB4SD4');
// #################################

$file_type = isset($_GET['file']) ? $_GET['file'] : '';
$expires = isset($_GET['expires']) ? (int)$_GET['expires'] : 0;
$hash = isset($_GET['hash']) ? $_GET['hash'] : '';

if (time() > $expires) {
    http_response_code(403);
    die('Error: Download link has expired.');
}

$expected_hash = hash_hmac('sha256', $file_type . $expires, SECRET_DOWNLOAD_KEY);
if (!hash_equals($expected_hash, $hash)) {
    http_response_code(403);
    die('Error: Invalid download link (tamper-proof check failed).');
}

$file_path = '';
$file_name = '';

if ($file_type === 'app') {
    $file_path = APP_FILE_PATH;
    $file_name = 'app.exe';
} elseif ($file_type === 'driver') {
    $file_path = DRIVER_FILE_PATH;
    $file_name = 'chromedriver.exe';
} else {
    http_response_code(400);
    die('Error: Invalid file type specified.');
}

if (file_exists($file_path)) {
    header('Content-Description: File Transfer');
    header('Content-Type: application/octet-stream');
    header('Content-Disposition: attachment; filename="' . $file_name . '"');
    header('Expires: 0');
    header('Cache-Control: must-revalidate');
    header('Pragma: public');
    header('Content-Length: ' . filesize($file_path));
    readfile($file_path);
    exit;
} else {
    http_response_code(404);
    die('Error: File not found on the server.');
}
?>