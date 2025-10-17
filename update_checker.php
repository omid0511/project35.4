<?php
header("Content-Type: application/json; charset=UTF-8");

// ############ تنظیمات ############
define('LATEST_VERSION', '35.5'); // نسخه جدید برنامه شما
// ✅ مسیرهای زیر با آدرس سرور شما آپدیت شد
define('APP_FILE_PATH', '/home/madrese2/deu.verify724.com/updates/app.exe');
define('DRIVER_FILE_PATH', '/home/madrese2/deu.verify724.com/updates/chromedriver.exe');
define('SECRET_DOWNLOAD_KEY', 'lIIAFr191834VbJVcdo3sajFnB4SD4');
// #################################

$current_version = isset($_GET['current_version']) ? $_GET['current_version'] : '0.0';

$response = [
    'update_available' => false,
    'new_version' => LATEST_VERSION,
    'app_url' => null,
    'driver_url' => null
];

if (version_compare($current_version, LATEST_VERSION, '<')) {
    $response['update_available'] = true;
    
    $timestamp = time();
    $token_expiry = $timestamp + 300; // توکن به مدت 5 دقیقه معتبر است

    $app_hash = hash_hmac('sha256', 'app' . $token_expiry, SECRET_DOWNLOAD_KEY);
    $driver_hash = hash_hmac('sha256', 'driver' . $token_expiry, SECRET_DOWNLOAD_KEY);

    // مطمئن شو که این آدرس هم صحیح است
    $base_url = "https://deu.verify724.com/download_handler.php"; 
    $response['app_url'] = "{$base_url}?file=app&expires={$token_expiry}&hash={$app_hash}";
    $response['driver_url'] = "{$base_url}?file=driver&expires={$token_expiry}&hash={$driver_hash}";
}

echo json_encode($response);
?>