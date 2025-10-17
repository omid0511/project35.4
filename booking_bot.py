import time
import logging
import threading
from datetime import datetime
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, WebDriverException, ElementClickInterceptedException, NoSuchElementException
import os
import shutil
import random
import pyautogui
from playsound import playsound
import subprocess
import cv2
import numpy as np

def setup_logger():
    logger = logging.getLogger('booking_bot')
    logger.setLevel(logging.INFO)
    if logger.hasHandlers():
        logger.handlers.clear()
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    try:
        file_handler = logging.FileHandler('booking_log.txt', encoding='utf-8')
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        print(f"Error setting up file logger: {e}")
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger

logger = setup_logger()
slot_check_timer = None

def kill_chrome_processes(logger):
    logger.info("در حال بستن تمامی فرآیندهای Chrome و Chromedriver...")
    try:
        if os.name == 'nt':
            subprocess.run('taskkill /F /IM chrome.exe /T', check=False, shell=True, capture_output=True)
            subprocess.run('taskkill /F /IM chromedriver.exe /T', check=False, shell=True, capture_output=True)
        else:
            subprocess.run("pkill -f 'Google Chrome'", shell=True, check=False)
            subprocess.run("pkill -f 'chromedriver'", shell=True, check=False)
        logger.info("دستور بستن فرآیندها با موفقیت اجرا شد.")
    except Exception as e:
        logger.error(f"خطای غیرمنتظره در هنگام بستن فرآیندها: {e}")

def play_sound_in_thread(sound_file, disable_sound=False):
    if disable_sound:
        return
    def target():
        try:
            if os.path.exists(sound_file):
                playsound(sound_file)
            else:
                logger.warning(f"فایل صوتی یافت نشد: {sound_file}")
        except Exception as e:
            logger.error(f"خطا در پخش فایل صوتی '{sound_file}': {e}")
    threading.Thread(target=target, daemon=True).start()

def play_error_sound():
    logger.warning("به مدت مشخص شده هیچ اسلات جدیدی یافت نشد. پخش صدای خطا به عنوان هشدار.")
    play_sound_in_thread('error.mp3')

def reset_slot_check_timer(disable_error_sound, error_sound_delay_minutes):
    global slot_check_timer
    if slot_check_timer and slot_check_timer.is_alive():
        slot_check_timer.cancel()
    if not disable_error_sound:
        delay_seconds = error_sound_delay_minutes * 60
        slot_check_timer = threading.Timer(delay_seconds, play_error_sound)
        slot_check_timer.daemon = True
        slot_check_timer.start()

def click_captcha_area(logger, driver, captcha_delay, stop_event):
    """
    تابع نهایی و حرفه‌ای برای کلیک کپچا با استفاده از دو الگو (دو مرحله‌ای).
    """
    logger.info("کپچای Cloudflare شناسایی شد. شروع فرآیند تشخیص دو مرحله‌ای...")
    
    # بارگذاری الگوها
    main_template_path = 'captcha.jpg'
    clickable_area_template_path = 'captcha_green_area.jpg'

    if not os.path.exists(main_template_path) or not os.path.exists(clickable_area_template_path):
        logger.error(f"یک یا هر دو فایل الگوی کپچا یافت نشدند: '{main_template_path}', '{clickable_area_template_path}'")
        return False

    main_template = cv2.imread(main_template_path, cv2.IMREAD_GRAYSCALE)
    clickable_template = cv2.imread(clickable_area_template_path, cv2.IMREAD_GRAYSCALE)

    if main_template is None or clickable_template is None:
        logger.error("خطا در خواندن فایل‌های الگوی کپچا.")
        return False
        
    green_w, green_h = clickable_template.shape[::-1]

    for attempt in range(5):
        if stop_event.is_set(): return False
        
        if "Just a moment..." not in driver.title:
            logger.info("کپچا با موفقیت حل شده است.")
            return True

        logger.info(f"تلاش شماره {attempt + 1} برای کلیک روی کپچا. انتظار به مدت {captcha_delay} ثانیه قبل از کلیک.")
        for _ in range(captcha_delay):
            if stop_event.is_set(): return False
            time.sleep(1)
        if stop_event.is_set(): return False

        try:
            # گرفتن اسکرین‌شات از کل صفحه
            screenshot = pyautogui.screenshot()
            screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
            gray_screenshot = cv2.cvtColor(screenshot_cv, cv2.COLOR_BGR2GRAY)

            # --- مرحله 1: پیدا کردن ویجت اصلی کپچا در کل صفحه ---
            main_res = cv2.matchTemplate(gray_screenshot, main_template, cv2.TM_CCOEFF_NORMED)
            _, main_max_val, _, main_max_loc = cv2.minMaxLoc(main_res)
            
            threshold = 0.8
            if main_max_val >= threshold:
                top_left_main = main_max_loc
                w_main, h_main = main_template.shape[::-1]
                bottom_right_main = (top_left_main[0] + w_main, top_left_main[1] + h_main)

                # --- مرحله 2: جستجوی ناحیه سبز فقط در محدوده ویجت اصلی ---
                # یک تصویر جدید فقط از محدوده ویجت کپچا برش می‌دهیم
                captcha_roi = gray_screenshot[top_left_main[1]:bottom_right_main[1], top_left_main[0]:bottom_right_main[0]]
                
                green_res = cv2.matchTemplate(captcha_roi, clickable_template, cv2.TM_CCOEFF_NORMED)
                _, green_max_val, _, green_max_loc = cv2.minMaxLoc(green_res)

                if green_max_val >= threshold:
                    # مختصات ناحیه سبز نسبت به کل صفحه محاسبه می‌شود
                    top_left_green_absolute = (top_left_main[0] + green_max_loc[0], top_left_main[1] + green_max_loc[1])
                    
                    # انتخاب یک نقطه رندوم در مرکز ناحیه سبز
                    x = random.randint(top_left_green_absolute[0] + 5, top_left_green_absolute[0] + green_w - 5)
                    y = random.randint(top_left_green_absolute[1] + 5, top_left_green_absolute[1] + green_h - 5)
                    
                    logger.info(f"ناحیه قابل کلیک با اطمینان {green_max_val:.2f} پیدا شد. انتقال ماوس به نقطه ({x}, {y}) برای کلیک.")
                    pyautogui.moveTo(x, y, duration=random.uniform(0.5, 1.5))
                    pyautogui.click()
                    
                    logger.info("روی ناحیه کپچا کلیک شد. انتظار به مدت 10 ثانیه برای بررسی نتیجه.")
                    time.sleep(10)

                    if "Just a moment..." not in driver.title:
                        logger.info("کپچا در این تلاش با موفقیت حل شد.")
                        return True
                    else:
                        logger.warning("صفحه کپچا پس از کلیک همچنان باقی است. تلاش مجدد...")
                else:
                    logger.warning("ویجت اصلی کپچا پیدا شد اما ناحیه سبز قابل کلیک در آن یافت نشد.")
                    time.sleep(3)
            else:
                logger.warning(f"الگوی اصلی کپچا در صفحه پیدا نشد (بالاترین شباهت: {main_max_val:.2f}).")
                time.sleep(5)

        except Exception as e:
            logger.error(f"خطای غیرمنتظره در هنگام پردازش تصویر کپچا: {e}", exc_info=True)
            return False
            
    logger.error("پس از چندین تلاش، کپچا حل نشد.")
    return False

def run_booking_process(email, password, desired_month, stop_event, mode, refresh_min, refresh_max, captcha_delay, captcha_enabled, slot_selection_strategy, disable_error_sound, disable_slot_sound, error_sound_delay_minutes):
    logger.info("="*60)
    logger.info(f"🚀 شروع فرآیند رزرو برای متقاضی: {email} | حالت: {mode.upper()}")
    reset_slot_check_timer(disable_error_sound, error_sound_delay_minutes)

    profile_dir = os.path.join(os.getcwd(), 'chrome_profile', email)
    driver_path = os.path.join(os.getcwd(), 'chromedriver.exe')
    extensions_dir = os.path.join(os.getcwd(), 'extensions')
    booking_successful = False
    driver = None
    
    if mode == 'long':
        kill_chrome_processes(logger)
        if os.path.exists(profile_dir):
            shutil.rmtree(profile_dir, ignore_errors=True)
        os.makedirs(profile_dir, exist_ok=True)
        try:
            options = uc.ChromeOptions()
            options.add_argument("--start-maximized")
            options.add_argument(f"--user-data-dir={profile_dir}")
            options.page_load_strategy = 'eager'
            prefs = { "credentials_enable_service": False, "profile.password_manager_enabled": False }
            options.add_experimental_option("prefs", prefs)

            if os.path.exists(extensions_dir):
                for item in os.listdir(extensions_dir):
                    if item.endswith('.crx'):
                        extension_path = os.path.join(extensions_dir, item)
                        options.add_extension(extension_path)
                        logger.info(f"افزونه '{item}' با موفقیت افزوده شد.")
            
            driver = uc.Chrome(options=options, use_subprocess=True, driver_executable_path=driver_path)
            driver.maximize_window()
            driver.set_page_load_timeout(60)
            logger.info("مرورگر در حالت Long با موفقیت راه‌اندازی شد و تا پایان فرآیند باز خواهد ماند.")
        except WebDriverException as e:
            logger.critical(f"خطای WebDriver در هنگام راه‌اندازی اولیه در حالت Long: {e}")
            return 'failed'

    while not stop_event.is_set():
        try:
            if mode == 'short':
                kill_chrome_processes(logger)
                if os.path.exists(profile_dir):
                    shutil.rmtree(profile_dir, ignore_errors=True)
                    logger.info(f"پروفایل مرورگر برای {email} پاکسازی شد.")
                os.makedirs(profile_dir, exist_ok=True)
            
                options = uc.ChromeOptions()
                options.add_argument("--start-maximized")
                options.add_argument(f"--user-data-dir={profile_dir}")
                options.page_load_strategy = 'eager'
                prefs = { "credentials_enable_service": False, "profile.password_manager_enabled": False }
                options.add_experimental_option("prefs", prefs)

                if os.path.exists(extensions_dir):
                    for item in os.listdir(extensions_dir):
                        if item.endswith('.crx'):
                            extension_path = os.path.join(extensions_dir, item)
                            options.add_extension(extension_path)
                            logger.info(f"افزونه '{item}' با موفقیت افزوده شد.")

                driver = uc.Chrome(options=options, use_subprocess=True, driver_executable_path=driver_path)
                driver.maximize_window()
                driver.set_page_load_timeout(60)

            wait = WebDriverWait(driver, 20)
            
            BASE_URL = "https://visas-de.tlscontact.com/en-us/country/ir/vac/irTHR2de"
            logger.info(f"در حال باز کردن آدرس اصلی سایت: {BASE_URL}")
            driver.get(BASE_URL)
            
            if "Access denied" in driver.title or "Attention Required!" in driver.title:
                logger.critical(f"دسترسی توسط Cloudflare مسدود شد. عنوان صفحه: '{driver.title}'. فرآیند برای {email} متوقف می‌شود.")
                return 'blocked'

            if "Just a moment..." in driver.title and captcha_enabled:
                if not click_captcha_area(logger, driver, captcha_delay, stop_event):
                    if mode == 'long': return 'failed'
                    continue

            try:
                logger.info("در حال کلیک روی دکمه ورود به حساب کاربری.")
                login_button = WebDriverWait(driver, 15).until(EC.element_to_be_clickable((By.XPATH, "//a[@href='/en-us/login']")))
                login_button.click()
                logger.info("در حال وارد کردن ایمیل و رمز عبور.")
                wait.until(EC.presence_of_element_located((By.ID, "email-input-field"))).send_keys(email)
                driver.find_element(By.ID, "password-input-field").send_keys(password)
                driver.find_element(By.ID, "btn-login").click()
                logger.info("ایمیل و رمز عبور ارسال شد.")
            except Exception as e:
                logger.error(f"خطا در مرحله ورود به حساب کاربری: {e}", exc_info=True)
                if mode == 'long':
                    logger.critical("در حالت Long، دکمه ورود پیدا نشد. فرآیند ری‌استارت می‌شود.")
                    driver.quit()
                    kill_chrome_processes(logger)
                    if os.path.exists(profile_dir):
                        shutil.rmtree(profile_dir, ignore_errors=True)
                    os.makedirs(profile_dir, exist_ok=True)
                    driver = uc.Chrome(options=options, use_subprocess=True, driver_executable_path=driver_path)
                    driver.maximize_window()
                    driver.set_page_load_timeout(60)
                    continue
                else:
                    continue
            
            try:
                invalid_credentials_xpath = "//p[@class='tls-input_error-label' and text()='Invalid username or password.']"
                WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.XPATH, invalid_credentials_xpath)))
                logger.critical(f"ورود ناموفق برای {email}: نام کاربری یا رمز عبور اشتباه است.")
                return 'expired'
            except TimeoutException:
                logger.info("نام کاربری و رمز عبور صحیح است.")

            if "Attention Required! | Cloudflare" in driver.title:
                logger.warning("صفحه بلاک Cloudflare پس از ورود شناسایی شد. در حال تلاش برای دور زدن...")
                driver.get(BASE_URL)
            
            try:
                select_button = wait.until(EC.presence_of_element_located((By.XPATH, "(//button[@data-testid='btn-select-group'])[1]")))
                driver.execute_script("arguments[0].click();", select_button)
                logger.info("روی دکمه 'Select' برای اولین گروه متقاضیان با موفقیت کلیک شد.")
            except Exception as e:
                logger.error(f"خطا در یافتن و کلیک روی دکمه 'Select': {e}", exc_info=True)
                if mode == 'long': return 'failed'
                continue

            try:
                time.sleep(2)
                WebDriverWait(driver, 5).until(EC.element_to_be_clickable((By.XPATH, "//button[contains(@class, 'osano-cm-accept')]"))).click()
                logger.info("بنر کوکی با موفقیت پذیرفته شد.")
            except TimeoutException:
                logger.info("بنر کوکی یافت نشد. ادامه فرآیند...")
            
            try:
                book_appointment_btn = wait.until(EC.element_to_be_clickable((By.ID, "book-appointment-btn")))
                driver.execute_script("arguments[0].scrollIntoView(true); arguments[0].click();", book_appointment_btn)
                wait.until(EC.url_contains("appointment-booking"))
                logger.info("✅ با موفقیت به صفحه تقویم رزرو وقت هدایت شدید.")
            except Exception as e:
                logger.error(f"خطا در کلیک روی دکمه 'Book Appointment': {e}", exc_info=True)
                if mode == 'long': return 'failed'
                continue

            if desired_month == 'next_month':
                try:
                    logger.info("در حال تلاش برای رفتن به تقویم ماه بعد.")
                    next_month_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-testid='btn-next-month-available']")))
                    driver.execute_script("arguments[0].click();", next_month_btn)
                    time.sleep(1)
                    logger.info("با موفقیت به ماه بعد منتقل شد.")
                except Exception as e:
                    logger.warning(f"امکان رفتن به ماه بعد وجود نداشت. دکمه یافت نشد یا قابل کلیک نبود. خطا: {e}")
            
            calendar_loop_active = True
            is_first_calendar_loop = True
            while not stop_event.is_set() and calendar_loop_active:
                reset_slot_check_timer(disable_error_sound, error_sound_delay_minutes)
                
                if "Germany visa application centre | TLScontact" in driver.title:
                    logger.warning("نشست شما منقضی شده است (Session Timeout).")
                    if mode == 'long':
                        logger.info("حالت Long: در حال تلاش برای ورود مجدد بدون بستن مرورگر...")
                        driver.get(BASE_URL)
                        calendar_loop_active = False
                        continue
                    else:
                        logger.info("حالت Short: فرآیند از ابتدا ری‌استارت می‌شود.")
                        kill_chrome_processes(logger)
                        break
                
                if "Just a moment..." in driver.title and captcha_enabled:
                    logger.warning("کپچا در حین بررسی تقویم شناسایی شد.")
                    if not click_captcha_area(logger, driver, captcha_delay, stop_event):
                        break

                if stop_event.is_set(): break

                if not is_first_calendar_loop:
                    refresh_delay = random.randint(refresh_min, refresh_max)
                    logger.info(f"در حال کلیک روی دکمه ماه فعلی (به جای رفرش) پس از {refresh_delay} ثانیه...")
                    for _ in range(refresh_delay):
                        if stop_event.is_set(): break
                        time.sleep(1)
                    if stop_event.is_set(): break
                    try:
                        current_month_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-testid='btn-current-month-available']")))
                        driver.execute_script("arguments[0].click();", current_month_btn)
                        time.sleep(1)
                    except WebDriverException as e:
                        logger.error(f"خطای WebDriver هنگام کلیک روی دکمه ماه: {e}. فرآیند ری‌استارت می‌شود.")
                        break
                is_first_calendar_loop = False

                try:
                    if book_first_available_slot(driver, stop_event, slot_selection_strategy, logger, disable_slot_sound):
                        booking_successful = True
                        calendar_loop_active = False
                    else:
                        if "appointment-booking" not in driver.current_url:
                            logger.error(f"از صفحه تقویم خارج شده‌اید. آدرس فعلی: {driver.current_url}. فرآیند ری‌استارت می‌شود.")
                            break
                except TimeoutException:
                    if "appointment-booking" not in driver.current_url:
                        logger.error(f"دیگر در صفحه رزرو وقت نیستید. آدرس فعلی: {driver.current_url}. فرآیند ری‌استارت می‌شود.")
                        break

            if stop_event.is_set(): break

            if booking_successful:
                try:
                    logger.info("یک اسلات با موفقیت انتخاب شد. در حال نهایی کردن رزرو...")
                    
                    confirm_order_btn = wait.until(EC.element_to_be_clickable((By.ID, "btn-confirm-order-summary")))
                    driver.execute_script("arguments[0].click();", confirm_order_btn)
                    logger.info("روی دکمه تایید خلاصه سفارش کلیک شد.")

                    go_to_payment_btn = wait.until(EC.element_to_be_clickable((By.ID, "go-to-tls-payment-0")))
                    driver.execute_script("arguments[0].click();", go_to_payment_btn)
                    logger.info("روی دکمه 'Proceed to checkout' کلیک شد.")

                    try:
                        ok_button = WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.XPATH, "//button[normalize-space()='Ok' and @class='btn btn-primary btn-lg btn-confirm']")))
                        driver.execute_script("arguments[0].click();", ok_button)
                        logger.info("روی دکمه 'Ok' در پاپ‌آپ تایید کلیک شد.")
                    except TimeoutException:
                        logger.info("پاپ‌آپ 'Ok' یافت نشد، ادامه به صفحه پرداخت.")
                    
                    logger.info("در حال جستجو برای گزینه 'Pay later'.")
                    pay_later_div_xpath = "//h3[normalize-space()='Pay later in our office']/ancestor::div[contains(@class, 'payment-option')]"
                    pay_later_element = wait.until(EC.presence_of_element_located((By.XPATH, pay_later_div_xpath)))
                    
                    actions = ActionChains(driver)
                    actions.move_to_element(pay_later_element).click().perform()
                    logger.info("گزینه 'Pay later in our office' با موفقیت انتخاب شد.")

                    confirm_submit_btn = WebDriverWait(driver, 30).until(EC.element_to_be_clickable((By.ID, "confirm_submit")))
                    driver.execute_script("arguments[0].click();", confirm_submit_btn)
                    logger.info("روی دکمه نهایی تایید کلیک شد.")
                    
                    logger.info("در انتظار پیام نهایی تایید رزرو...")
                    confirmation_xpath = "//h2[normalize-space()='Congratulations, your appointment is booked!']"
                    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.XPATH, confirmation_xpath)))
                    time.sleep(1)

                    logger.info("🎉🎉 وقت با موفقیت رزرو شد! 🎉🎉")
                    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
                    screenshot_filename = f"APPOINTMENT_{email.split('@')[0]}_{timestamp}.png"
                    driver.save_screenshot(screenshot_filename)
                    logger.info(f"اسکرین‌شات نهایی در این مسیر ذخیره شد: {screenshot_filename}")

                    if slot_check_timer: slot_check_timer.cancel()
                    return 'booked'
                except Exception as e:
                    logger.error(f"خطایی در مراحل نهایی‌سازی رزرو برای {email} رخ داد: {e}", exc_info=True)
                    logger.warning("مرورگر برای تکمیل دستی فرآیند باز خواهد ماند.")
                    time.sleep(3600)
                    if slot_check_timer: slot_check_timer.cancel()
                    return 'failed'
            
            if mode == 'long' and not stop_event.is_set() and "Germany visa application centre" not in driver.title:
                 logger.info("حلقه تقویم به پایان رسید، اما رزروی انجام نشد. فرآیند برای ورود مجدد ادامه می‌یابد.")
            elif mode == 'short':
                break

        except WebDriverException as e:
            if stop_event.is_set(): break
            logger.error(f"مرورگر WebDriver برای {email} کرش کرد. تلاش برای راه‌اندازی مجدد. خطا: {e}")
            if mode == 'long':
                logger.critical("خطای WebDriver در حالت Long قابل بازیابی نیست. فرآیند متوقف می‌شود.")
                return 'failed'
            time.sleep(5)
            continue
        except Exception as e:
            if stop_event.is_set(): break
            logger.error(f"یک خطای غیرمنتظره باعث شکست فرآیند رزرو برای {email} شد. نوع خطا: {type(e).__name__} - {e}", exc_info=True)
            if mode == 'long':
                logger.critical("خطای غیرمنتظره در حالت Long. فرآیند متوقف می‌شود.")
                return 'failed'
            time.sleep(10)
            continue
            
        finally:
            if mode == 'short' and driver:
                driver.quit()
                logger.info(f"جلسه مرورگر (حالت Short) برای {email} بسته شد.")
    
    if driver:
        driver.quit()
        logger.info(f"جلسه مرورگر (حالت Long یا توقف دستی) برای {email} بسته شد.")

    if slot_check_timer: slot_check_timer.cancel()
    
    status = 'stopped'
    if stop_event.is_set():
        logger.warning(f"فرآیند رزرو برای {email} به درخواست کاربر متوقف شد.")
    else:
        logger.info(f"فرآیند برای {email} به طور کامل خاتمه یافت.")
        
    return status

def book_first_available_slot(driver, stop_event, slot_selection_strategy, logger, disable_slot_sound):
    """
    تابع بهینه‌سازی شده برای پیدا کردن و رزرو سریع اسلات.
    """
    SLOT_XPATH = "//button[@data-testid='btn-available-slot']"
    BOOK_BUTTON_XPATH = "//button[contains(., 'Book your appointment')]"
    logger.info("در حال جستجو برای اسلات‌های زمانی موجود در تقویم...")

    try:
        initial_slots = WebDriverWait(driver, 5).until(EC.presence_of_all_elements_located((By.XPATH, SLOT_XPATH)))
        slot_count = len(initial_slots)
        if slot_count == 0:
            logger.info("در این بررسی هیچ اسلات خالی یافت نشد.")
            return False
        logger.info(f"تعداد {slot_count} اسلات خالی پیدا شد! در حال آماده شدن برای رزرو یکی از آن‌ها.")
        play_sound_in_thread('beep.mp3', disable_sound=disable_slot_sound)
    except TimeoutException:
        logger.info("در بازه زمانی مشخص شده، هیچ اسلات خالی یافت نشد.")
        return False

    slot_text = "N/A"
    all_available_slots = driver.find_elements(By.XPATH, SLOT_XPATH)
    
    if slot_selection_strategy == 'latest':
        slots_to_try = all_available_slots[::-1]
    elif slot_selection_strategy == 'random':
        random.shuffle(all_available_slots)
        slots_to_try = all_available_slots
    else:
        slots_to_try = all_available_slots

    for slot_to_try in slots_to_try:
        if stop_event.is_set(): return False
        try:
            slot_text = slot_to_try.text
            logger.info(f"تلاش برای کلیک و رزرو اسلات: {slot_text}")
            
            driver.execute_script("arguments[0].click();", slot_to_try)

            book_button_clicked = False
            start_time = time.time()
            while time.time() - start_time < 5:
                if stop_event.is_set(): return False
                try:
                    book_btn = driver.find_element(By.XPATH, BOOK_BUTTON_XPATH)
                    if book_btn.is_enabled():
                        driver.execute_script("arguments[0].click();", book_btn)
                        book_button_clicked = True
                        break
                except (NoSuchElementException, ElementClickInterceptedException):
                    time.sleep(0.05)
                    continue
            
            if not book_button_clicked:
                logger.warning(f"دکمه Book برای اسلات '{slot_text}' در زمان مشخص شده فعال نشد. تلاش با اسلات بعدی...")
                continue

            WebDriverWait(driver, 15).until(
                EC.any_of(
                    EC.presence_of_element_located((By.ID, "btn-confirm-order-summary")),
                    EC.presence_of_element_located((By.XPATH, "//h2[normalize-space()='Congratulations, your appointment is booked!']")),
                    EC.url_contains("payment")
                )
            )
            logger.info("با موفقیت روی دکمه 'Book' کلیک شد و به صفحه خلاصه یا پرداخت هدایت شدید.")
            return True

        except (TimeoutException, WebDriverException):
            logger.warning(f"اسلات '{slot_text}' به احتمال زیاد توسط کاربر دیگری گرفته شده یا خطایی رخ داده. در حال تلاش مجدد...")
            try:
                current_month_btn = WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-testid='btn-current-month-available']")))
                driver.execute_script("arguments[0].click();", current_month_btn)
                WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.XPATH, SLOT_XPATH)))
                all_available_slots = driver.find_elements(By.XPATH, SLOT_XPATH)
                if slot_selection_strategy == 'latest': slots_to_try = all_available_slots[::-1]
                elif slot_selection_strategy == 'random': random.shuffle(all_available_slots); slots_to_try = all_available_slots
                else: slots_to_try = all_available_slots
            except Exception as recovery_error:
                logger.error(f"خطا در بازیابی تقویم پس از تلاش ناموفق: {recovery_error}")
                return False
            continue
        except Exception as e:
            logger.error(f"یک خطای غیرمنتظره هنگام تلاش برای رزرو اسلات رخ داد. خطا: {e}", exc_info=True)
            return False

    logger.warning("تمام تلاش‌ها برای رزرو اسلات‌های پیدا شده ناموفق بود. صفحه برای بررسی بعدی آماده می‌شود.")
    return False