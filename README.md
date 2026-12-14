# OS Cursor Studio

برنامه‌ای برای **تجربه زنده و اعمال کرسرهای سیستم‌عامل‌های مختلف روی ویندوز**، با محیط شبیه‌ساز تعاملی (Live Playground)، فایل‌های چندرزولوشن `.cur` و انیمیشن‌های `.ani` واقعی، و پشتیبان‌گیری خودکار برای بازگردانی ایمن کرسر اصلی ویندوز.

## سیستم‌عامل‌های موجود (۱۲ بسته کامل × ۱۵ نقش کرسر)

- **مدرن:** `macOS Sequoia` (توپ رنگین‌کمانی مک)، `Windows 11 Fluent Dark`، `ChromeOS` (اسپینر ۴ رنگ گوگل)
- **لینوکس:** `Ubuntu Yaru`، `KDE Plasma Breeze`، `GNOME Adwaita`
- **کلاسیک و رترو:** `Windows 7 Aero`، `Windows XP Luna`، `Windows 95 / 98`، `Classic Mac OS 9` (ساعت مچی)، `Haiku OS (BeOS)`، `Amiga Workbench 3.1` (ابر خواب Zzz)

## روش اجرا

1. دوبار کلیک روی فایل **`Launch OS Cursor Studio.bat`** یا **`OS Cursor Studio.pyw`**
2. یا اجرای دستور زیر در ترمینال:
   ```powershell
   python run_app.py
   ```

## دستورات کمکی ترمینال (اختیاری)

```powershell
# پیش‌ساخت همه بسته‌های کرسر
python run_app.py --generate-only

# اعمال مستقیم یک بسته از ترمینال
python run_app.py --apply macos_sequoia --size 48

# بازگردانی ایمن کرسر اصلی ویندوز از نسخه پشتیبان
python run_app.py --restore
```
