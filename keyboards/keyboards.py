"""
Keyboards and Inline Markups in natural, polite Persian (فارسی).
Includes full keyboards for Library, Lockers, Sports Committee, Pamphlets, and Modular Admin Panel.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)

# =========================================================================
# Main Menu Keyboards
# =========================================================================

def get_main_menu_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    """صفحه کلید اصلی ربات بر اساس دسترسی کاربر"""
    buttons = [
        [
            KeyboardButton(text="🔍 جستجوی سریع (کتاب یا استاد)")
        ],
        [
            KeyboardButton(text="📚 کتابخانه و امانت کتاب"),
            KeyboardButton(text="🗄️ امور کمدها و قرعه‌کشی")
        ],
        [
            KeyboardButton(text="⚽️ رویدادها و سانس‌های ورزشی"),
            KeyboardButton(text="👨‍🏫 کتب و جزوات اساتید")
        ],
        [
            KeyboardButton(text="👤 وضعیت من و مدارک"),
            KeyboardButton(text="📞 ارتباط با شورای صنفی")
        ]
    ]
    if is_admin:
        buttons.append([KeyboardButton(text="👑 پنل مدیریت شورا")])

    return ReplyKeyboardMarkup(
        keyboard=buttons,
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="یکی از گزینه‌های زیر را انتخاب نمایید:"
    )

def get_cancel_reply_keyboard() -> ReplyKeyboardMarkup:
    """دکمه انصراف و بازگشت در حین ورود داده‌های متنی یا فرم‌ها"""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 بازگشت")]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

# =========================================================================
# Authentication Keyboards
# =========================================================================

def get_admin_verification_inline_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """کیبورد تأیید یا رد مدرک توسط ادمین شورا"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ تأیید مدرک و عضویت", callback_data=f"verify_accept:{user_id}"),
                InlineKeyboardButton(text="❌ رد مدرک دانشجو", callback_data=f"verify_reject:{user_id}")
            ]
        ]
    )

# =========================================================================
# Library Keyboards & Course Hierarchy
# =========================================================================

def get_library_categories_keyboard() -> InlineKeyboardMarkup:
    """درختواره شاخه‌های اصلی دروس کتابخانه و بخش‌های دانشجویی"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🧬 دروس مهندسی پزشکی (تخصصی و پایه)", callback_data="lib_cat:bme")],
            [InlineKeyboardButton(text="📐 دروس سرویس ریاضی", callback_data="lib_cat:math")],
            [InlineKeyboardButton(text="⚡ دروس سرویس فیزیک", callback_data="lib_cat:physics")],
            [InlineKeyboardButton(text="🕌 دروس معارف اسلامی", callback_data="lib_cat:islamic")],
            [InlineKeyboardButton(text="📖 دروس عمومی دانشگاه", callback_data="lib_cat:general")],
            [
                InlineKeyboardButton(text="📥 کتاب‌های درخواستی من", callback_data="lib_my_requests"),
                InlineKeyboardButton(text="📖 کتاب‌های تحویل‌گرفته من", callback_data="lib_my_finalized_loans")
            ],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی", callback_data="lib_home")]
        ]
    )

def get_bme_subcategories_keyboard() -> InlineKeyboardMarkup:
    """زیرشاخه‌های گرایش‌های مهندسی پزشکی"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🩺 دروس پایه و بدون گرایش", callback_data="lib_subcat:bme_general")],
            [InlineKeyboardButton(text="⚡ گرایش بیوالکتریک", callback_data="lib_subcat:bme_bioelectric")],
            [InlineKeyboardButton(text="🦾 گرایش بیومکانیک", callback_data="lib_subcat:bme_biomechanic")],
            [InlineKeyboardButton(text="🧪 گرایش بیومتریال", callback_data="lib_subcat:bme_biomaterial")],
            [InlineKeyboardButton(text="🔙 بازگشت به دسته‌بندی کتابخانه", callback_data="lib_back_to_cats")]
        ]
    )

def get_math_courses_keyboard() -> InlineKeyboardMarkup:
    """دروس سرویس ریاضی"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="ریاضی ۱", callback_data="lib_course:ریاضی ۱"),
                InlineKeyboardButton(text="ریاضی ۲", callback_data="lib_course:ریاضی ۲")
            ],
            [
                InlineKeyboardButton(text="معادلات دیفرانسیل", callback_data="lib_course:معادلات دیفرانسیل"),
                InlineKeyboardButton(text="ریاضیات مهندسی", callback_data="lib_course:ریاضیات مهندسی")
            ],
            [
                InlineKeyboardButton(text="آمار و احتمالات", callback_data="lib_course:آمار و احتمالات مهندسی"),
                InlineKeyboardButton(text="محاسبات عددی", callback_data="lib_course:محاسبات عددی")
            ],
            [InlineKeyboardButton(text="🔙 بازگشت به دسته‌بندی کتابخانه", callback_data="lib_back_to_cats")]
        ]
    )

def get_physics_courses_keyboard() -> InlineKeyboardMarkup:
    """دروس سرویس فیزیک"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="فیزیک ۱ (مکانیک)", callback_data="lib_course:فیزیک ۱"),
                InlineKeyboardButton(text="فیزیک ۲ (الکتریسیته و مغناطیس)", callback_data="lib_course:فیزیک ۲")
            ],
            [InlineKeyboardButton(text="🔙 بازگشت به دسته‌بندی کتابخانه", callback_data="lib_back_to_cats")]
        ]
    )

def get_general_courses_keyboard() -> InlineKeyboardMarkup:
    """دروس عمومی"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="فارسی عمومی", callback_data="lib_course:فارسی"),
                InlineKeyboardButton(text="زبان عمومی", callback_data="lib_course:زبان عمومی")
            ],
            [
                InlineKeyboardButton(text="تربیت بدنی ۱", callback_data="lib_course:تربیت بدنی ۱"),
                InlineKeyboardButton(text="تربیت بدنی ۲", callback_data="lib_course:تربیت بدنی ۲")
            ],
            [InlineKeyboardButton(text="🔙 بازگشت به دسته‌بندی کتابخانه", callback_data="lib_back_to_cats")]
        ]
    )

def get_islamic_courses_keyboard() -> InlineKeyboardMarkup:
    """دروس معارف اسلامی"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="دروس معارف و اندیشه اسلامی", callback_data="lib_course:دروس معارف")],
            [InlineKeyboardButton(text="🔙 بازگشت به دسته‌بندی کتابخانه", callback_data="lib_back_to_cats")]
        ]
    )

def get_book_details_keyboard(book_id: int, has_digital: bool, available_qty: int, is_borrowable: bool = True, is_global_enabled: bool = True, is_active_for_loan: bool = None) -> InlineKeyboardMarkup:
    """دکمه‌های اقدام روی یک کتاب خاص"""
    if is_active_for_loan is not None:
        is_borrowable = is_active_for_loan
    buttons = []
    if has_digital:
        buttons.append([InlineKeyboardButton(text="📥 دریافت مستقیم فایل دیجیتال (PDF)", callback_data=f"book_dl:{book_id}")])

    if not is_global_enabled:
        buttons.append([InlineKeyboardButton(text="⛔ امانت فیزیکی کتابخانه موقتاً بسته است", callback_data="lib_borrowing_disabled")])
    elif not is_borrowable:
        buttons.append([InlineKeyboardButton(text="⛔ امکان امانت فیزیکی این کتاب غیرفعال است", callback_data="book_loan_disabled")])
    elif available_qty > 0:
        buttons.append([InlineKeyboardButton(text=f"📦 رزرو امانت فیزیکی (فریز ۷۲ ساعته) [موجود: {available_qty} جلد]", callback_data=f"book_reserve:{book_id}")])
    else:
        buttons.append([InlineKeyboardButton(text="⚠️ نسخه فیزیکی موجود نیست", callback_data="book_out_of_stock")])

    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به فهرست دسته‌ها", callback_data="lib_back_to_cats")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# =========================================================================
# Locker Module Keyboards
# =========================================================================

def get_locker_main_keyboard(has_active_locker: bool = False, has_application: bool = False, is_open: bool = True) -> InlineKeyboardMarkup:
    """منوی اصلی امور کمدهای دانشجویی"""
    buttons = []
    if not has_active_locker and not has_application:
        if is_open:
            buttons.append([InlineKeyboardButton(text="📝 ثبت‌نام در قرعه‌کشی کمد دانشجویی", callback_data="locker_apply_start")])
        else:
            buttons.append([InlineKeyboardButton(text="🔒 ثبت‌نام کمد (در حال حاضر بسته است)", callback_data="locker_apply_closed")])
    elif has_active_locker:
        buttons.append([InlineKeyboardButton(text="🚪 کمد من", callback_data="cb_my_locker")])

    buttons.append([InlineKeyboardButton(text="📊 پیگیری وضعیت درخواست کمد", callback_data="locker_status")])
    buttons.append([InlineKeyboardButton(text="💳 ارسال تصویر فیش واریز (برندگان)", callback_data="locker_upload_receipt")])
    buttons.append([InlineKeyboardButton(text="🔑 درخواست تسویه کمد و عودت کلید", callback_data="locker_settlement_request")])
    buttons.append([InlineKeyboardButton(text="ℹ️ قوانین و ضوابط واگذاری کمد", callback_data="locker_rules")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_locker_type_keyboard() -> InlineKeyboardMarkup:
    """انتخاب نوع ثبت‌نام کمد (تکی یا دونفره)"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👤 ثبت‌نام تکی (ضریب شانس عادی)", callback_data="locker_type:single")],
            [InlineKeyboardButton(text="👥 ثبت‌نام دونفره (۲ برابر شانس قرعه‌کشی ⭐️)", callback_data="locker_type:pair")],
            [InlineKeyboardButton(text="❌ انصراف", callback_data="locker_cancel")]
        ]
    )

def get_admin_receipt_approval_keyboard(app_id: int) -> InlineKeyboardMarkup:
    """کیبورد تأیید یا رد فیش واریز کمد توسط ادمین"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ تأیید فیش و تخصیص کمد", callback_data=f"approve_receipt:{app_id}"),
                InlineKeyboardButton(text="❌ رد فیش", callback_data=f"reject_receipt:{app_id}")
            ]
        ]
    )

# =========================================================================
# Sports Committee Keyboards (دانشجویی و ادمین)
# =========================================================================

def get_sports_student_main_keyboard(sessions_list: list) -> InlineKeyboardMarkup:
    """فهرست سانس‌ها و رویدادهای ورزشی فعال برای دانشجویان"""
    buttons = []
    for s in sessions_list:
        cost_str = "رایگان" if s.cost == 0 else f"{s.cost:,} تومان"
        cap_str = f"ظرفیت: {s.capacity} نفر" if s.capacity else "ظرفیت: آزاد"
        buttons.append([
            InlineKeyboardButton(
                text=f"🏃‍♂️ {s.title} ({cost_str})",
                callback_data=f"sports_view:{s.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="📋 وضعیت ثبت‌نام‌های ورزشی من", callback_data="sports_my_status")])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی", callback_data="back_to_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_sports_session_details_keyboard(session_id: int, user_status: str = None, has_cost: bool = False) -> InlineKeyboardMarkup:
    """اقدام روی یک سانس ورزشی"""
    buttons = []
    if not user_status:
        buttons.append([InlineKeyboardButton(text="📝 ثبت‌نام در این سانس", callback_data=f"sports_reg:{session_id}")])
    elif user_status == "applied":
        buttons.append([InlineKeyboardButton(text="⏳ در انتظار تأیید اولیه شورا", callback_data="noop")])
    elif user_status == "selected_pending_payment":
        buttons.append([InlineKeyboardButton(text="💳 ارسال فیش واریز هزینه", callback_data=f"sports_upload_receipt:{session_id}")])
    elif user_status == "payment_submitted":
        buttons.append([InlineKeyboardButton(text="⏳ فیش ارسال شده (در انتظار تأیید)", callback_data="noop")])
    elif user_status == "finalized":
        buttons.append([InlineKeyboardButton(text="✅ ثبت‌نام شما نهایی و قطعی است", callback_data="noop")])
    elif user_status == "rejected":
        buttons.append([InlineKeyboardButton(text="❌ درخواست رد شده", callback_data="noop")])

    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به لیست سانس‌ها", callback_data="sports_student_home")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# =========================================================================
# Professors & Pamphlets Keyboards
# =========================================================================

def get_professors_list_keyboard(professors: list[str]) -> InlineKeyboardMarkup:
    """فهرست اساتید جهت انتخاب"""
    buttons = []
    row = []
    for prof in professors:
        row.append(InlineKeyboardButton(text=f"👨‍🏫 {prof}", callback_data=f"prof_view:{prof}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی", callback_data="prof_home")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_pamphlets_list_keyboard(pamphlets: list) -> InlineKeyboardMarkup:
    """فهرست جزوات یک استاد"""
    buttons = []
    for p in pamphlets:
        buttons.append([
            InlineKeyboardButton(
                text=f"📄 {p.title} ({p.course_name})",
                callback_data=f"pamphlet_get:{p.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به لیست اساتید", callback_data="prof_back_to_list")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# =========================================================================
# Admin Panel & Sub-Panels Keyboards
# =========================================================================

from config import settings

LOCKER_AUTH_ADMIN_ID = settings.locker_admin_id_list[0] if settings.locker_admin_id_list else 0

def get_admin_panel_keyboard(user_id: int = None) -> InlineKeyboardMarkup:
    """منوی پیشخوان اصلی مدیریت شورا با فیلتر سطح دسترسی"""
    if user_id is not None and settings.is_locker_admin(user_id):
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔐 احراز هویت دانشجویان", callback_data="admin_verify_students")],
                [InlineKeyboardButton(text="🚪 مدیریت کمدها", callback_data="admin_lockers")],
                [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی ربات", callback_data="back_to_menu")]
            ]
        )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📚 پنل مدیریت کتابخانه", callback_data="admin_subpanel_library")],
            [InlineKeyboardButton(text="🚪 پنل مدیریت کمدها", callback_data="admin_subpanel_lockers")],
            [InlineKeyboardButton(text="⚽️ پنل مدیریت انجمن ورزش", callback_data="admin_subpanel_sports")],
            [InlineKeyboardButton(text="📑 پنل مدیریت اساتید و جزوات", callback_data="admin_subpanel_professors")],
            [InlineKeyboardButton(text="👥 پنل مدیریت کاربران و احراز هویت", callback_data="admin_subpanel_users")],
            [InlineKeyboardButton(text="🔍 استعلام جامع پرونده و تسویه حساب", callback_data="admin_settle_search")],
            [InlineKeyboardButton(text="📢 ارسال پیام همگانی / تبلیغات", callback_data="admin_broadcast")],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی ربات", callback_data="back_to_menu")]
        ]
    )

get_admin_main_keyboard = get_admin_panel_keyboard

def get_admin_library_subpanel_keyboard(is_enabled: bool = True, is_active_for_loan: bool = None) -> InlineKeyboardMarkup:
    """زیرپنل ۱: مدیریت کتابخانه و امانات"""
    if is_active_for_loan is not None:
        is_enabled = is_active_for_loan
    toggle_loan_text = f"📖 وضعیت کلی امانت: {'🟢 باز' if is_enabled else '🔴 بسته'}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 مشاهده و مدیریت تمام کتاب‌ها", callback_data="admin_lib_list_books:1")],
            [InlineKeyboardButton(text="📦 مدیریت امانات و درخواست‌های جاری", callback_data="admin_lib_active_loans:1")],
            [InlineKeyboardButton(text=toggle_loan_text, callback_data="toggle_global_borrowing")],
            [InlineKeyboardButton(text="➕ ثبت کتاب جدید / اهدایی", callback_data="admin_add_book")],
            [InlineKeyboardButton(text="📚 آپلود نسخه دیجیتال کتاب", callback_data="admin_upload_digital_book")],
            [InlineKeyboardButton(text="📢 ارسال اعلان عودت بر اساس تاریخ", callback_data="admin_lib_return_alert_by_date")],
            [InlineKeyboardButton(text="📊 دریافت خروجی اکسل امانات کتاب", callback_data="admin_export_books")],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی مدیریت", callback_data="admin_back_to_panel")]
        ]
    )

def get_admin_lockers_subpanel_keyboard() -> InlineKeyboardMarkup:
    """زیرپنل ۲: مدیریت جامع کمدها"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔍 جستجوی کمد با شماره", callback_data="admin_lockers_search")],
            [InlineKeyboardButton(text="➕ افزودن کمد جدید", callback_data="admin_add_locker")],
            [InlineKeyboardButton(text="✏️ مدیریت و ویرایش شماره و سابقه کمدها", callback_data="admin_lockers_manage_numbers:1")],
            [InlineKeyboardButton(text="👥 فهرست متقاضیان (در انتظار قرعه‌کشی)", callback_data="admin_lockers_manage_applicants:1")],
            [InlineKeyboardButton(text="🏆 فهرست برندگان و وضعیت واریز", callback_data="admin_lockers_winners:1")],
            [InlineKeyboardButton(text="⚙️ تنظیمات قرعه‌کشی و ورودی‌های مجاز", callback_data="admin_lockers_lottery_config")],
            [InlineKeyboardButton(text="🎲 مدیریت و اجرای قرعه‌کشی", callback_data="admin_lottery_menu")],
            [InlineKeyboardButton(text="💳 فیش‌های واریزی در انتظار تأیید", callback_data="admin_lockers_pending_receipts")],
            [InlineKeyboardButton(text="📋 درخواست‌های تسویه کمد", callback_data="admin_locker_settlement_list")],
            [InlineKeyboardButton(text="📊 آمار تفصیلی و کمدهای خالی", callback_data="admin_lockers_detailed_stats")],
            [InlineKeyboardButton(text="🔒 فعال/غیرفعال‌سازی ثبت‌نام کمد", callback_data="admin_toggle_locker_reg")],
            [InlineKeyboardButton(text="📊 دریافت خروجی اکسل کمدها", callback_data="admin_export_lockers")],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی مدیریت", callback_data="admin_back_to_panel")]
        ]
    )

def get_admin_sports_subpanel_keyboard() -> InlineKeyboardMarkup:
    """زیرپنل ۳: مدیریت انجمن ورزش"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ ایجاد رویداد / سانس ورزشی جدید", callback_data="admin_sports_create")],
            [InlineKeyboardButton(text="📋 فهرست سانس‌ها و مدیریت متقاضیان", callback_data="admin_sports_list:1")],
            [InlineKeyboardButton(text="💳 بررسی فیش‌های واریزی ورزش", callback_data="admin_sports_receipts:1")],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی مدیریت", callback_data="admin_back_to_panel")]
        ]
    )

def get_admin_professors_subpanel_keyboard() -> InlineKeyboardMarkup:
    """زیرپنل ۴: مدیریت اساتید و جزوات"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📋 مشاهده تمام جزوات و اساتید", callback_data="admin_prof_list_all:1")],
            [InlineKeyboardButton(text="➕ بارگذاری جزوه جدید استاد", callback_data="admin_add_pamphlet")],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی مدیریت", callback_data="admin_back_to_panel")]
        ]
    )

def get_admin_users_subpanel_keyboard() -> InlineKeyboardMarkup:
    """زیرپنل ۵: مدیریت کاربران و احراز هویت"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏳ دانشجویان در انتظار تأیید", callback_data="admin_pending_verifications")],
            [InlineKeyboardButton(text="✅ فهرست دانشجویان تأیید شده (به تفکیک ورودی)", callback_data="admin_users_approved_list:1")],
            [InlineKeyboardButton(text="🔍 استعلام جامع پرونده و تعهدات دانشجو", callback_data="admin_user_comprehensive_lookup")],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی مدیریت", callback_data="admin_back_to_panel")]
        ]
    )

def get_pending_verification_keyboard(user_id: int, has_next: bool = False, next_user_id: int = 0) -> InlineKeyboardMarkup:
    """کیبورد بررسی تکی مدارک دانشجو در پنل ادمین"""
    buttons = [
        [
            InlineKeyboardButton(text="✅ تأیید هویت", callback_data=f"admin_verify_accept:{user_id}"),
            InlineKeyboardButton(text="❌ رد مدارک", callback_data=f"admin_verify_reject:{user_id}")
        ]
    ]
    if has_next:
        buttons.append([InlineKeyboardButton(text="⏩ نفر بعدی", callback_data=f"admin_verify_view:{next_user_id}")])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کاربران", callback_data="admin_subpanel_users")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_admin_locker_details_keyboard(locker, capacity: int = 1, location: str = "-", is_in_lottery: bool = True) -> InlineKeyboardMarkup:
    """کیبورد جزئیات و ویرایش کامل مشخصات کمد برای ادمین"""
    if hasattr(locker, "id"):
        locker_id = locker.id
        cap = getattr(locker, "capacity", 1) or 1
        loc = getattr(locker, "location", None)
        in_lottery = getattr(locker, "is_in_lottery", True)
    else:
        locker_id = int(locker)
        cap = capacity or 1
        loc = location
        in_lottery = is_in_lottery

    loc_str = loc if (loc and loc.strip() and loc != "-") else "تنظیم نشده"
    cap_str = 'دونفره' if cap == 2 else 'تک‌نفره'
    lottery_str = 'بله ✅' if in_lottery else 'خیر ❌'

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"👥 ظرفیت: {cap_str}", callback_data=f"toggle_cap:{locker_id}")],
            [InlineKeyboardButton(text=f"📍 موقعیت: {loc_str}", callback_data=f"edit_loc:{locker_id}")],
            [InlineKeyboardButton(text=f"🎲 حضور در قرعه‌کشی: {lottery_str}", callback_data=f"toggle_lottery:{locker_id}")],
            [InlineKeyboardButton(text="👤 ویرایش صاحب فعلی", callback_data=f"admin_edit_locker_owner:{locker_id}")],
            [InlineKeyboardButton(text="✏️ ویرایش صاحب قبلی", callback_data=f"edit_prev_owner:{locker_id}")],
            [InlineKeyboardButton(text="🔙 بازگشت به لیست کمدها", callback_data="admin_lockers_manage_numbers:1")]
        ]
    )

def get_edit_locker_owner_prompt_keyboard(locker_id: int) -> InlineKeyboardMarkup:
    """کیبورد هنگام ویرایش صاحب کمد با امکان تخلیه کمد یا انصراف"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑 تخلیه کمد (بدون صاحب)", callback_data=f"admin_clear_locker_owner:{locker_id}")],
            [InlineKeyboardButton(text="🔙 انصراف و بازگشت", callback_data=f"admin_cancel_edit_owner:{locker_id}")]
        ]
    )

def get_admin_settlement_actions_keyboard(app_id: int) -> InlineKeyboardMarkup:
    """کیبورد اقدامات درخواست تسویه کمد برای ادمین"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⏰ تعیین زمان تحویل کلید", callback_data=f"admin_settle_schedule:{app_id}"),
                InlineKeyboardButton(text="✅ تأیید نهایی تسویه و آزادسازی کمد", callback_data=f"admin_settle_finalize:{app_id}")
            ],
            [InlineKeyboardButton(text="🔙 بازگشت به درخواست‌های تسویه", callback_data="admin_lockers_settlements:1")]
        ]
    )

def get_back_to_lockers_keyboard() -> InlineKeyboardMarkup:
    """دکمه بازگشت به پنل مدیریت کمدها"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")]
        ]
    )

def get_applicant_management_keyboard(application_id: int) -> InlineKeyboardMarkup:
    """کیبورد مدیریت متقاضی شامل حذف"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑️ حذف متقاضی", callback_data=f"delete_applicant:{application_id}")],
            [InlineKeyboardButton(text="🔙 بازگشت به فهرست متقاضیان", callback_data="admin_lockers_manage_applicants:1")]
        ]
    )

def get_locker_capacity_keyboard() -> InlineKeyboardMarkup:
    """انتخاب ظرفیت کمد جدید توسط ادمین"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👤 تک‌نفره", callback_data="admin_locker_cap:تک‌نفره"),
                InlineKeyboardButton(text="👥 دونفره", callback_data="admin_locker_cap:دونفره")
            ],
            [InlineKeyboardButton(text="🔙 انصراف و بازگشت", callback_data="admin_subpanel_lockers")]
        ]
    )

def get_lottery_admin_keyboard(is_open: bool) -> InlineKeyboardMarkup:
    """مدیریت قرعه‌کشی کمدها توسط ادمین"""
    toggle_text = "🔒 بستن مهلت ثبت‌نام" if is_open else "🔓 بازگشایی ثبت‌نام کمد"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 به‌روزرسانی گزارش ظرفیت", callback_data="admin_lottery_refresh_report")],
            [InlineKeyboardButton(text="🎲 اجرای پیش‌نمایش قرعه‌کشی", callback_data="admin_lottery_run")],
            [InlineKeyboardButton(text=toggle_text, callback_data="admin_lottery_toggle")],
            [InlineKeyboardButton(text="📢 ارسال اعلان پرداخت به برندگان", callback_data="admin_lottery_notify_winners")],
            [InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")]
        ]
    )

def get_lottery_preview_keyboard() -> InlineKeyboardMarkup:
    """کیبورد تأیید یا لغو پیش‌نمایش قرعه‌کشی کمدها"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ تأیید نهایی نتایج و ارسال پیام واریز به برندگان", callback_data="confirm_lottery_results")],
            [InlineKeyboardButton(text="❌ لغو نتایج", callback_data="cancel_lottery_preview")]
        ]
    )

def get_book_management_keyboard(book, has_digital: bool = False, is_borrowable: bool = True) -> InlineKeyboardMarkup:
    """دکمه‌های اقدام روی کارت مدیریت کتاب"""
    if hasattr(book, "id"):
        book_id = book.id
        has_digital = getattr(book, "has_digital", False)
        is_borrowable = getattr(book, "is_borrowable", True)
    else:
        book_id = int(book)

    borrow_status_text = f"📦 امکان امانت کتاب: {'مجاز ✅' if is_borrowable else 'مسدود ⛔'}"
    buttons = [
        [
            InlineKeyboardButton(text=borrow_status_text, callback_data=f"toggle_book_borrow:{book_id}")
        ],
        [
            InlineKeyboardButton(text="✏️ ویرایش مشخصات (عنوان/نویسنده)", callback_data=f"admin_book_edit_meta:{book_id}"),
            InlineKeyboardButton(text="📦 ویرایش تعداد موجودی", callback_data=f"admin_book_edit_qty:{book_id}")
        ]
    ]
    if has_digital:
        buttons.append([InlineKeyboardButton(text="❌ حذف فایل دیجیتال PDF", callback_data=f"admin_book_remove_pdf:{book_id}")])
    else:
        buttons.append([InlineKeyboardButton(text="📄 الصاق فایل PDF دیجیتال", callback_data=f"admin_book_attach_pdf:{book_id}")])

    buttons.append([
        InlineKeyboardButton(text="🗑️ حذف کتاب از سیستم", callback_data=f"admin_book_delete_confirm:{book_id}")
    ])
    buttons.append([
        InlineKeyboardButton(text="🔙 بازگشت به لیست کتاب‌ها", callback_data="admin_lib_list_books:1")
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_pamphlet_management_keyboard(pamphlet_id: int) -> InlineKeyboardMarkup:
    """دکمه‌های اقدام روی کارت مدیریت جزوه استاد"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ ویرایش نام درس / استاد", callback_data=f"admin_pamphlet_edit:{pamphlet_id}"),
                InlineKeyboardButton(text="🔄 تعویض فایل PDF", callback_data=f"admin_pamphlet_replace:{pamphlet_id}")
            ],
            [
                InlineKeyboardButton(text="🗑️ حذف جزوه از مخزن", callback_data=f"admin_pamphlet_del_confirm:{pamphlet_id}")
            ],
            [
                InlineKeyboardButton(text="🔙 بازگشت به لیست جزوات", callback_data="admin_prof_list_all:1")
            ]
        ]
    )

def get_user_management_keyboard(user_id: int, is_verified: bool) -> InlineKeyboardMarkup:
    """دکمه‌های اقدام روی پرونده کاربر در پنل ادمین"""
    verify_text = "❌ لغو وضعیت تأیید (تعلیق)" if is_verified else "✅ تأیید دستی هویت"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✏️ ویرایش نام", callback_data=f"admin_user_edit_name:{user_id}"),
                InlineKeyboardButton(text="✏️ ویرایش شماره دانشجویی", callback_data=f"admin_user_edit_sid:{user_id}")
            ],
            [
                InlineKeyboardButton(text=verify_text, callback_data=f"admin_user_toggle_verify:{user_id}")
            ],
            [
                InlineKeyboardButton(text="🗑️ حذف کاربر از سامانه", callback_data=f"admin_user_del_confirm:{user_id}")
            ],
            [
                InlineKeyboardButton(text="🔙 بازگشت به پنل کاربران", callback_data="admin_subpanel_users")
            ]
        ]
    )

def get_pagination_keyboard(prefix: str, current_page: int, total_pages: int, back_callback: str) -> InlineKeyboardMarkup:
    """کیبورد پیمایش صفحات (Pagination)"""
    nav_buttons = []
    if current_page > 1:
        nav_buttons.append(InlineKeyboardButton(text="◀️ صفحه قبل", callback_data=f"{prefix}:{current_page - 1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"📄 {current_page} از {max(1, total_pages)}", callback_data="noop"))
    if current_page < total_pages:
        nav_buttons.append(InlineKeyboardButton(text="صفحه بعد ▶️", callback_data=f"{prefix}:{current_page + 1}"))

    return InlineKeyboardMarkup(
        inline_keyboard=[
            nav_buttons,
            [InlineKeyboardButton(text="🔙 بازگشت", callback_data=back_callback)]
        ]
    )
