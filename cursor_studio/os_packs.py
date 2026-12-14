"""Metadata, styling tokens, and cursor role definitions for 12 OS cursor packs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class CursorRoleSpec:
    role: str
    registry_key: str
    title_fa: str
    title_en: str
    animated: bool = False


CURSOR_ROLES: Tuple[CursorRoleSpec, ...] = (
    CursorRoleSpec("Arrow", "Arrow", "نشانگر عادی", "Normal Select"),
    CursorRoleSpec("Hand", "Hand", "لینک و دکمه", "Link Select"),
    CursorRoleSpec("IBeam", "IBeam", "انتخاب متن", "Text Select"),
    CursorRoleSpec("Wait", "Wait", "مشغول (انتظار)", "Busy", animated=True),
    CursorRoleSpec("AppStarting", "AppStarting", "در حال اجرا", "Working in Background", animated=True),
    CursorRoleSpec("Help", "Help", "راهنما", "Help Select"),
    CursorRoleSpec("Crosshair", "Crosshair", "نشانگر دقیق", "Precision Select"),
    CursorRoleSpec("No", "No", "غیرمجاز", "Unavailable"),
    CursorRoleSpec("SizeNS", "SizeNS", "تغییر اندازه عمودی", "Vertical Resize"),
    CursorRoleSpec("SizeWE", "SizeWE", "تغییر اندازه افقی", "Horizontal Resize"),
    CursorRoleSpec("SizeNWSE", "SizeNWSE", "تغییر اندازه مورب ↘", "Diagonal Resize 1"),
    CursorRoleSpec("SizeNESW", "SizeNESW", "تغییر اندازه مورب ↙", "Diagonal Resize 2"),
    CursorRoleSpec("SizeAll", "SizeAll", "جابجایی", "Move"),
    CursorRoleSpec("NWPen", "NWPen", "قلم و ترسیم", "Handwriting"),
    CursorRoleSpec("UpArrow", "UpArrow", "انتخاب جایگزین", "Alternate Select"),
)

ROLE_BY_NAME: Dict[str, CursorRoleSpec] = {r.role: r for r in CURSOR_ROLES}


@dataclass(frozen=True)
class OSPackSpec:
    pack_id: str
    name: str
    subtitle_fa: str
    category: str  # "modern" | "linux" | "retro"
    category_fa: str
    era: str
    vendor: str
    description_fa: str
    accent_color: str
    fill_color: Tuple[int, int, int, int]
    outline_color: Tuple[int, int, int, int]
    detail_color: Tuple[int, int, int, int]
    arrow_variant: str
    hand_variant: str
    wait_variant: str
    wait_frames: int
    wait_jiffies: int
    pixel_art: bool = False
    shadow_alpha: int = 85
    shadow_offset: Tuple[float, float] = (0.035, 0.055)
    shadow_blur: float = 0.03


OS_PACKS: Tuple[OSPackSpec, ...] = (
    OSPackSpec(
        pack_id="macos_sequoia",
        name="macOS Sequoia",
        subtitle_fa="اپل • پیکان مشکی و توپ رنگین‌کمانی",
        category="modern",
        category_fa="مدرن",
        era="2024",
        vendor="Apple",
        description_fa="\u200fطراحی شناخته‌شده اپل با پیکان مشکی لبه سفید، دستکش سفید و اسپینر چرخان رنگین‌کمانی مک",
        accent_color="#007AFF",
        fill_color=(18, 18, 20, 255),
        outline_color=(255, 255, 255, 255),
        detail_color=(0, 122, 255, 255),
        arrow_variant="mac_arrow",
        hand_variant="mac_glove",
        wait_variant="beachball",
        wait_frames=18,
        wait_jiffies=3,
        pixel_art=False,
        shadow_alpha=85,
    ),
    OSPackSpec(
        pack_id="win11_fluent",
        name="Windows 11 Fluent Dark",
        subtitle_fa="مایکروسافت • تیره مدرن و حلقه آبی",
        category="modern",
        category_fa="مدرن",
        era="2024",
        vendor="Microsoft",
        description_fa="\u200fپیکان تیره مدرن الهام‌گرفته از زبان طراحی فلوئنت ویندوز ۱۱ با حاشیه یخی و حلقه انتظار آبی روان",
        accent_color="#60CDFF",
        fill_color=(28, 34, 46, 255),
        outline_color=(244, 248, 255, 255),
        detail_color=(96, 205, 255, 255),
        arrow_variant="fluent_arrow",
        hand_variant="dark_hand",
        wait_variant="fluent_ring",
        wait_frames=20,
        wait_jiffies=3,
        pixel_art=False,
        shadow_alpha=95,
    ),
    OSPackSpec(
        pack_id="chromeos",
        name="ChromeOS",
        subtitle_fa="گوگل • اسپینر چهاررنگ متریال",
        category="modern",
        category_fa="مدرن",
        era="2024",
        vendor="Google",
        description_fa="\u200fکرسر نرم و گرد کروم‌اواس با کنتراست بالا و انیمیشن انتظار چهاررنگ اختصاصی گوگل",
        accent_color="#4285F4",
        fill_color=(26, 28, 32, 255),
        outline_color=(255, 255, 255, 255),
        detail_color=(66, 133, 244, 255),
        arrow_variant="chromeos_arrow",
        hand_variant="mac_glove",
        wait_variant="google_4color",
        wait_frames=20,
        wait_jiffies=3,
        pixel_art=False,
        shadow_alpha=80,
    ),
    OSPackSpec(
        pack_id="ubuntu_yaru",
        name="Ubuntu Yaru",
        subtitle_fa="اوبونتو • تم یارو با حلقه نارنجی",
        category="linux",
        category_fa="لینوکس",
        era="2024",
        vendor="Canonical",
        description_fa="\u200fکرسر مدرن و خوش‌فرم یارو در اوبونتو با بدنه ذغالی، حاشیه سفید شفاف و انیمیشن نارنجی اوبونتو",
        accent_color="#E95420",
        fill_color=(42, 39, 44, 255),
        outline_color=(255, 255, 255, 255),
        detail_color=(233, 84, 32, 255),
        arrow_variant="yaru_arrow",
        hand_variant="dark_hand",
        wait_variant="segmented_ring",
        wait_frames=18,
        wait_jiffies=3,
        pixel_art=False,
        shadow_alpha=85,
    ),
    OSPackSpec(
        pack_id="kde_breeze",
        name="KDE Plasma Breeze",
        subtitle_fa="لینوکس پلاسما • فیروزه‌ای هندسی",
        category="linux",
        category_fa="لینوکس",
        era="2024",
        vendor="KDE",
        description_fa="\u200fکرسر دقیق و تیز بریز در میزکار پلاسما با حاشیه شفاف و چرخش دایره‌ای فیروزه‌ای",
        accent_color="#3DAEE9",
        fill_color=(35, 38, 41, 255),
        outline_color=(252, 252, 252, 255),
        detail_color=(61, 174, 233, 255),
        arrow_variant="breeze_arrow",
        hand_variant="dark_hand",
        wait_variant="plasma_arc",
        wait_frames=18,
        wait_jiffies=3,
        pixel_art=False,
        shadow_alpha=80,
    ),
    OSPackSpec(
        pack_id="gnome_adwaita",
        name="GNOME Adwaita",
        subtitle_fa="فدورا و گنوم • آبی آدوایتا",
        category="linux",
        category_fa="لینوکس",
        era="2024",
        vendor="GNOME",
        description_fa="\u200fظاهر مدرن آدوایتا در فدورا و گنوم با گوشه‌های نرم، تراز دقیق و اسپینر آبی کلاسیک گنوم",
        accent_color="#3584E4",
        fill_color=(29, 30, 34, 255),
        outline_color=(255, 255, 255, 255),
        detail_color=(53, 132, 228, 255),
        arrow_variant="adwaita_arrow",
        hand_variant="dark_hand",
        wait_variant="adwaita_ring",
        wait_frames=18,
        wait_jiffies=3,
        pixel_art=False,
        shadow_alpha=80,
    ),
    OSPackSpec(
        pack_id="win7_aero",
        name="Windows 7 Aero",
        subtitle_fa="ویندوز ۲۰۰۹ • شیشه‌ای با حلقه آبی",
        category="retro",
        category_fa="کلاسیک و رترو",
        era="2009",
        vendor="Microsoft",
        description_fa="\u200fتجربه نوستالژیک ویندوز ویستا و ۷ با پیکان سفید شفاف و حلقه چرخان فیروزه‌ای آئرو",
        accent_color="#22B8CF",
        fill_color=(252, 253, 255, 255),
        outline_color=(22, 28, 36, 255),
        detail_color=(34, 184, 207, 255),
        arrow_variant="aero_arrow",
        hand_variant="light_hand",
        wait_variant="aero_ring",
        wait_frames=18,
        wait_jiffies=3,
        pixel_art=False,
        shadow_alpha=75,
    ),
    OSPackSpec(
        pack_id="winxp",
        name="Windows XP Luna",
        subtitle_fa="ویندوز ۲۰۰۱ • سایه و ساعت‌شنی آبی",
        category="retro",
        category_fa="کلاسیک و رترو",
        era="2001",
        vendor="Microsoft",
        description_fa="\u200fکرسر خاطره‌انگیز ویندوز اکس‌پی با سایه معروف و ساعت‌شنی شیشه‌ای آبی در حال ریزش",
        accent_color="#2E86DE",
        fill_color=(255, 255, 255, 255),
        outline_color=(16, 16, 18, 255),
        detail_color=(46, 134, 222, 255),
        arrow_variant="xp_arrow",
        hand_variant="light_hand",
        wait_variant="hourglass_xp",
        wait_frames=16,
        wait_jiffies=4,
        pixel_art=False,
        shadow_alpha=85,
        shadow_offset=(0.06, 0.075),
        shadow_blur=0.025,
    ),
    OSPackSpec(
        pack_id="win95",
        name="Windows 95 / 98",
        subtitle_fa="ویندوز ۱۹۹۵ • پیکسلی و ساعت‌شنی",
        category="retro",
        category_fa="کلاسیک و رترو",
        era="1995",
        vendor="Microsoft",
        description_fa="\u200fکرسر پیکسلی خالص دهه ۹۰ بدون تاری و سایه نرم، همراه با ساعت‌شنی پیکسلی چرخان",
        accent_color="#008080",
        fill_color=(255, 255, 255, 255),
        outline_color=(0, 0, 0, 255),
        detail_color=(218, 175, 55, 255),
        arrow_variant="win95_arrow",
        hand_variant="win95_hand",
        wait_variant="hourglass_pixel",
        wait_frames=12,
        wait_jiffies=5,
        pixel_art=True,
        shadow_alpha=0,
    ),
    OSPackSpec(
        pack_id="macos_classic",
        name="Classic Mac OS 9",
        subtitle_fa="اپل ۱۹۹۹ • پیکسلی با ساعت مچی مک",
        category="retro",
        category_fa="کلاسیک و رترو",
        era="1999",
        vendor="Apple",
        description_fa="\u200fحس مکینتاش کلاسیک دهه ۹۰ با پیکان پیکسلی مشکی و ساعت مچی معروف انتظار در مک قدیم",
        accent_color="#4B5563",
        fill_color=(0, 0, 0, 255),
        outline_color=(255, 255, 255, 255),
        detail_color=(0, 0, 0, 255),
        arrow_variant="mac_classic",
        hand_variant="mac_classic_hand",
        wait_variant="wristwatch",
        wait_frames=12,
        wait_jiffies=5,
        pixel_art=True,
        shadow_alpha=0,
    ),
    OSPackSpec(
        pack_id="haiku_os",
        name="Haiku OS (BeOS)",
        subtitle_fa="هایکو • کرسر طلایی با چرخ‌دنده",
        category="retro",
        category_fa="کلاسیک و رترو",
        era="2001+",
        vendor="Haiku / Be Inc.",
        description_fa="\u200fسبک خاص و دوست‌داشتنی سیستم‌عامل هایکو با رنگ زرد کرم پرکنتراست و نشانگر چرخ‌دنده",
        accent_color="#FFB703",
        fill_color=(255, 232, 118, 255),
        outline_color=(20, 20, 22, 255),
        detail_color=(78, 168, 222, 255),
        arrow_variant="haiku_arrow",
        hand_variant="haiku_hand",
        wait_variant="haiku_gear",
        wait_frames=16,
        wait_jiffies=4,
        pixel_art=False,
        shadow_alpha=65,
    ),
    OSPackSpec(
        pack_id="amiga_workbench",
        name="Amiga Workbench 3.1",
        subtitle_fa="آمیگا ۱۹۹۲ • نارنجی با ابر خواب",
        category="retro",
        category_fa="کلاسیک و رترو",
        era="1992",
        vendor="Commodore",
        description_fa="\u200fکرسر نمادین آمیگا با رنگ نارنجی کلاسیک و نشانگر مشهور ابر خواب به جای ساعت‌شنی",
        accent_color="#FF5500",
        fill_color=(255, 85, 0, 255),
        outline_color=(0, 0, 0, 255),
        detail_color=(255, 255, 255, 255),
        arrow_variant="amiga_arrow",
        hand_variant="amiga_hand",
        wait_variant="amiga_zzz",
        wait_frames=12,
        wait_jiffies=6,
        pixel_art=True,
        shadow_alpha=0,
    ),
)

PACK_BY_ID: Dict[str, OSPackSpec] = {p.pack_id: p for p in OS_PACKS}
