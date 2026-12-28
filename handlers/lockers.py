import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

"""
Locker Module Handler.
Handles locker registration (single and pairs with 2x odds), status tracking,
receipt submission, and allocation.
"""
from typing import Optional
import html
import math
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload
from database.db import async_session_factory
from database.models import User, Locker, LockerLotteryPeriod, LockerApplication
from keyboards.keyboards import (
    get_locker_main_keyboard,
    get_locker_type_keyboard,
    get_admin_receipt_approval_keyboard,
    get_cancel_reply_keyboard,
    get_main_menu_keyboard
)
from services.lottery import promote_first_reserve_candidate, get_available_lottery_lockers_conditions
from config import settings

LOCKER_CARD_NUMBER = settings.PAYMENT_CARD_NUMBER
LOCKER_CARD_HOLDER = settings.PAYMENT_CARD_OWNER
LOCKER_PRICE = settings.LOCKER_PRICE
LOCKER_AUTH_ADMIN_ID = settings.locker_admin_id_list[0] if settings.locker_admin_id_list else 0

ACTIVE_BLOCKING_STATUSES = [
    "applied", "pending", "winner", "winner_pending_payment",
    "payment_pending", "payment_submitted", "key_delivered", "allocated"
]
INACTIVE_STATUSES = [
    "lost", "rejected", "cancelled", "deleted", "settled",
    "LOST", "REJECTED", "CANCELLED", "DELETED", "SETTLED"
]

def is_admin_user(user_id: int) -> bool:
    return settings.is_any_admin(user_id)

def normalize_student_id(sid: Optional[str]) -> str:
    """تبدیل ارقام فارسی/عربی به انگلیسی و حذف فاصله‌ها"""
    if not sid:
        return ""
    persian_digits = "۰۱۲۳۴۵۶۷۸۹"
    arabic_digits = "٠١٢٣٤٥٦٧٨٩"
    english_digits = "0123456789"
    translation_table = str.maketrans(persian_digits + arabic_digits, english_digits * 2)
    return str(sid).strip().translate(translation_table).replace(" ", "")

async def sync_user_with_preexisting_lockers(session, user_id: int, student_id: str) -> Optional[Locker]:
    """
    بررسی و اتصال خودکار کمدهای قبلی (ثبت‌شده از اکسل) به کاربر تلگرام بر اساس شماره دانشجویی.
    در صورت تطابق با دارنده اول یا دوم، کاربر به کمد متصل شده و وضعیت کمد 'allocated' می‌گردد.
    """
    raw_sid = str(student_id).strip() if student_id else ""
    norm_sid = normalize_student_id(raw_sid)

    # ۱. اگر کاربر قبلاً به کمدی متصل شده باشد، همان کمد برگردانده می‌شود
    if user_id and user_id > 0:
        stmt_linked = select(Locker).where(
            or_(
                Locker.allocated_user_id == user_id,
                Locker.allocated_partner_user_id == user_id
            ),
            Locker.status == "allocated"
        )
        linked_res = await session.execute(stmt_linked)
        already_linked = linked_res.scalars().first()
        if already_linked:
            return already_linked

    if not norm_sid:
        return None

    # ۲. جستجو در جدول کمدها بر اساس شماره دانشجویی دارنده قبلی/فعلی
    fa_digits = "۰۱۲۳۴۵۶۷۸۹"
    en_digits = "0123456789"
    fa_sid = norm_sid.translate(str.maketrans(en_digits, fa_digits))

    search_conditions = [
        Locker.current_owner_info.ilike(f"%{norm_sid}%"),
        Locker.current_owner_info.ilike(f"%{fa_sid}%")
    ]
    if raw_sid and raw_sid not in (norm_sid, fa_sid):
        search_conditions.append(Locker.current_owner_info.ilike(f"%{raw_sid}%"))

    stmt_candidates = select(Locker).where(
        Locker.current_owner_info.is_not(None),
        or_(*search_conditions)
    )
    res_candidates = await session.execute(stmt_candidates)
    candidates = res_candidates.scalars().all()

    for candidate in candidates:
        o1_sid = normalize_student_id(candidate.owner1_student_id or "")
        o2_sid = normalize_student_id(candidate.owner2_student_id or "")

        c_info = candidate.current_owner_info or ""
        parts = c_info.split(" و ")
        p1_text = parts[0] if len(parts) > 0 else c_info
        p2_text = parts[1] if len(parts) > 1 else ""

        is_owner1 = (o1_sid and o1_sid == norm_sid) or (norm_sid in normalize_student_id(p1_text))
        is_owner2 = (o2_sid and o2_sid == norm_sid) or (p2_text and norm_sid in normalize_student_id(p2_text))

        matched_slot = None
        if is_owner1:
            matched_slot = 1
        elif is_owner2:
            matched_slot = 2
        elif norm_sid in normalize_student_id(c_info):
            matched_slot = 1

        if matched_slot == 1:
            if user_id and user_id > 0:
                candidate.allocated_user_id = user_id
            candidate.status = "allocated"
            await session.commit()
            return candidate
        elif matched_slot == 2:
            if user_id and user_id > 0:
                candidate.allocated_partner_user_id = user_id
            candidate.status = "allocated"
            await session.commit()
            return candidate

    return None

router = Router()

class LockerApplyStates(StatesGroup):
    waiting_for_partner_info = State()

class LockerReceiptStates(StatesGroup):
    waiting_for_receipt_photo = State()

# =========================================================================
# Entry & Status
# =========================================================================

@router.message(F.text == "🗄️ امور کمدها و قرعه‌کشی")
async def open_lockers_menu(message: Message):
    """منوی اصلی امور کمدهای دانشجویی"""
    user_id = message.from_user.id

    async with async_session_factory() as session:
        # Check user verification
        u_stmt = select(User).where(User.id == user_id)
        u_res = await session.execute(u_stmt)
        user = u_res.scalars().first()

        if not user or not user.is_verified:
            await message.answer("⚠️ لطفاً ابتدا با دستور /start احراز هویت خود را تکمیل فرمایید.")
            return

        # Check / sync pre-existing locker (imported from Excel)
        active_locker = None
        if user and user.student_id:
            active_locker = await sync_user_with_preexisting_lockers(session, user_id, user.student_id)

        # Check if user already owns an active locker (if not returned by sync)
        if not active_locker:
            l_stmt = select(Locker).where(
                or_(
                    Locker.allocated_user_id == user_id,
                    Locker.allocated_partner_user_id == user_id
                ),
                Locker.status == "allocated"
            )
            l_res = await session.execute(l_stmt)
            active_locker = l_res.scalars().first()

        # Check registration period status
        p_stmt = select(LockerLotteryPeriod).order_by(LockerLotteryPeriod.id.desc())
        p_res = await session.execute(p_stmt)
        current_period = p_res.scalars().first()
        is_reg_open = (current_period is not None) and current_period.is_open

        # Check active application in the current cycle
        app_conditions = [
            or_(
                LockerApplication.user_id_1 == user_id,
                LockerApplication.user_id_2 == user_id
            ),
            LockerApplication.status.in_(ACTIVE_BLOCKING_STATUSES + ["reserve"])
        ]
        if current_period and is_reg_open:
            app_conditions.append(LockerApplication.lottery_id == current_period.id)

        app_stmt = (
            select(LockerApplication)
            .where(*app_conditions)
            .order_by(LockerApplication.id.desc())
        )
        app_res = await session.execute(app_stmt)
        existing_app = app_res.scalars().first()

    has_active_locker = active_locker is not None
    has_app = existing_app is not None

    status_intro = "🗄️ **سامانه واگذاری کمدهای دانشجویی دانشکده مهندسی پزشکی**\n\n"

    if not is_reg_open and not has_active_locker and not has_app:
        status_intro += "🔒 **وضعیت ثبت‌نام:** در حال حاضر ثبت‌نام کمد بسته است.\n\n"

    if has_active_locker:
        status_intro += (
            f"✅ **کمد من:**\n"
            f"▫️ **شماره کمد:** {active_locker.locker_number}\n"
            f"▫️ **طبقه:** {active_locker.floor}\n"
            f"▫️ **موقعیت:** {active_locker.location}\n"
            f"▫️ **وضعیت کلید:** {'تسویه شده' if active_locker.key_settled else 'در اختیار دانشجو'}\n\n"
            "⚠️ بر اساس ضوابط، دانشجوی دارای کمد فعال نمی‌تواند در قرعه‌کشی جدید شرکت نماید."
        )
    elif existing_app:
        status_map = {
            "pending": "⏳ ثبت‌نام شده و در انتظار اجرای قرعه‌کشی",
            "applied": "⏳ ثبت‌نام شده و در انتظار اجرای قرعه‌کشی",
            "winner": "🎉 برنده قرعه‌کشی (نیازمند واریز هزینه و ارسال فیش)",
            "winner_pending_payment": "🎉 برنده قرعه‌کشی (نیازمند واریز هزینه و ارسال فیش)",
            "payment_pending": "💳 فیش واریز ارسال شده و در انتظار تأیید شورا",
            "payment_submitted": "💳 فیش واریز ارسال شده و در انتظار تأیید شورا",
            "reserve": f"ℹ️ در لیست ذخیره (رتبه اولویت: {existing_app.reserve_rank or existing_app.lottery_rank or '-'})"
        }
        status_intro += (
            f"📊 **وضعیت درخواست فعلی شما:**\n"
            f"▫️ نوع ثبت‌نام: {'دونفره (۲ برابر شانس)' if existing_app.is_pair else 'تکی'}\n"
            f"▫️ وضعیت: {status_map.get(existing_app.status, existing_app.status)}\n\n"
        )
    else:
        status_intro += (
            "📌 جهت رفاه دانشجویان، واگذاری کمدها از طریق قرعه‌کشی با ضوابط عادلانه انجام می‌پذیرد.\n"
            "⭐️ **نکته مهم:** ثبت‌نام‌های **دونفره** شانس برنده شدن **۲ برابری** در الگوریتم قرعه‌کشی دارند!\n\n"
            "لطفاً یکی از گزینه‌های زیر را انتخاب فرمایید:"
        )

    await message.answer(
        status_intro,
        reply_markup=get_locker_main_keyboard(has_active_locker=has_active_locker, has_application=has_app, is_open=is_reg_open),
        parse_mode="Markdown"
    )

@router.callback_query(F.data.in_(["cb_my_locker", "my_locker", "locker_my"]))
async def cb_my_locker(callback: CallbackQuery):
    """نمایش مشخصات کمد من و هدایت مستقیم"""
    user_id = callback.from_user.id
    async with async_session_factory() as session:
        u_stmt = select(User).where(User.id == user_id)
        user = (await session.execute(u_stmt)).scalars().first()

        active_locker = None
        if user and user.student_id:
            active_locker = await sync_user_with_preexisting_lockers(session, user_id, user.student_id)

        if not active_locker:
            l_stmt = select(Locker).where(
                or_(
                    Locker.allocated_user_id == user_id,
                    Locker.allocated_partner_user_id == user_id
                ),
                Locker.status == "allocated"
            )
            active_locker = (await session.execute(l_stmt)).scalars().first()

    if not active_locker:
        await callback.answer("شما در حال حاضر کمدی ندارید.", show_alert=True)
        return

    msg = (
        "🚪 <b>کمد من</b>\n\n"
        f"▫️ <b>شماره کمد:</b> {active_locker.locker_number}\n"
        f"▫️ <b>طبقه:</b> {active_locker.floor}\n"
        f"▫️ <b>موقعیت:</b> {active_locker.location}\n"
        f"▫️ <b>وضعیت کلید:</b> {'تسویه شده' if active_locker.key_settled else 'در اختیار دانشجو'}\n"
    )
    if active_locker.capacity == 2:
        msg += "▫️ <b>نوع کمد:</b> مشترک (دونفره)\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 درخواست تسویه کمد و عودت کلید", callback_data="locker_settlement_request")],
        [InlineKeyboardButton(text="🔙 بازگشت به منوی کمدها", callback_data="open_lockers_menu")]
    ])
    try:
        await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await callback.message.answer(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "open_lockers_menu")
async def cb_open_lockers_menu(callback: CallbackQuery):
    """بازگشت به منوی اصلی کمدها از طریق کال‌بک"""
    await open_lockers_menu(callback.message)
    await callback.answer()

# =========================================================================
# Application Registration Flow
# =========================================================================

@router.callback_query(F.data == "locker_apply_closed")
async def cb_apply_closed(callback: CallbackQuery):
    """پیام اطلاع‌رسانی بسته بودن ثبت‌نام کمد"""
    await callback.answer("در حال حاضر ثبت‌نام کمد بسته است.", show_alert=True)

@router.callback_query(F.data == "locker_apply_start")
async def cb_apply_start(callback: CallbackQuery):
    """شروع ثبت‌نام کمد و انتخاب نوع (تکی یا دونفره)"""
    user_id = callback.from_user.id

    async with async_session_factory() as session:
        # Check active period
        p_stmt = select(LockerLotteryPeriod).order_by(LockerLotteryPeriod.id.desc())
        p_res = await session.execute(p_stmt)
        period = p_res.scalars().first()

        if not period or not period.is_open:
            await callback.answer("در حال حاضر ثبت‌نام کمد بسته است.", show_alert=True)
            return

        # Check entrance year restriction
        u_stmt = select(User).where(User.id == user_id)
        user = (await session.execute(u_stmt)).scalar_one_or_none()
        student_id_str = str(user.student_id).strip() if (user and user.student_id) else ""
        student_prefix = student_id_str[:3]

        if period.allowed_entrance_years and period.allowed_entrance_years.strip():
            if not student_prefix or not period.is_year_allowed(student_prefix):
                await callback.answer(
                    f"⛔ با توجه به مصوبه شورا، ورودی شما ({student_prefix or 'نامشخص'}) مجاز به ثبت‌نام در این دوره کمد نمی‌باشد.",
                    show_alert=True
                )
                return

        # Check user restriction (sync with pre-existing)
        existing_locker = await sync_user_with_preexisting_lockers(session, user_id, student_id_str)
        if not existing_locker:
            l_stmt = select(Locker).where(
                or_(
                    Locker.allocated_user_id == user_id,
                    Locker.allocated_partner_user_id == user_id
                ),
                Locker.status == "allocated"
            )
            existing_locker = (await session.execute(l_stmt)).scalars().first()

        if existing_locker:
            await callback.answer(f"⛔ شما در حال حاضر صاحب کمد شماره {existing_locker.locker_number} هستید و امکان ثبت‌نام مجدد ندارید.", show_alert=True)
            return

        # Check active application in this period
        active_app_stmt = select(LockerApplication).where(
            or_(
                LockerApplication.user_id_1 == user_id,
                LockerApplication.user_id_2 == user_id
            ),
            LockerApplication.lottery_id == period.id,
            LockerApplication.status.in_(ACTIVE_BLOCKING_STATUSES)
        )
        if (await session.execute(active_app_stmt)).scalars().first():
            await callback.answer("شما در حال حاضر یک درخواست فعال در این دوره دارید.", show_alert=True)
            return

    text = (
        f"📝 **ثبت‌نام {period.title}**\n\n"
        "لطفاً نوع درخواست خود را مشخص فرمایید:\n\n"
        "۱. 👤 **ثبت‌نام تکی:** با ضریب شانس عادی (۱ سهم)\n"
        "۲. 👥 **ثبت‌نام دونفره:** ثبت‌نام مشترک با یک همگروهی با **۲ برابر شانس قرعه‌کشی** ⭐️"
    )
    await callback.message.edit_text(text, reply_markup=get_locker_type_keyboard(), parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data == "locker_cancel")
async def cb_locker_cancel(callback: CallbackQuery, state: FSMContext):
    """لغو فرآیند ثبت‌نام کمد"""
    await state.clear()
    await callback.message.delete()
    await callback.answer("فرآیند ثبت‌نام کمد لغو شد.")

@router.callback_query(F.data == "locker_type:single")
async def cb_apply_single(callback: CallbackQuery):
    """تکمیل ثبت‌نام تکی کمد"""
    user_id = callback.from_user.id

    async with async_session_factory() as session:
        p_stmt = select(LockerLotteryPeriod).where(LockerLotteryPeriod.is_open == True).order_by(LockerLotteryPeriod.id.desc())
        p_res = await session.execute(p_stmt)
        period = p_res.scalars().first()

        if not period:
            await callback.answer("مهلت ثبت‌نام به پایان رسیده است.", show_alert=True)
            return

        # Check entrance year restriction
        u_stmt = select(User).where(User.id == user_id)
        user = (await session.execute(u_stmt)).scalar_one_or_none()
        student_id_str = str(user.student_id).strip() if (user and user.student_id) else ""
        student_prefix = student_id_str[:3]

        if period.allowed_entrance_years and period.allowed_entrance_years.strip():
            if not student_prefix or not period.is_year_allowed(student_prefix):
                await callback.answer(
                    f"⛔ با توجه به مصوبه شورا، ورودی شما ({student_prefix or 'نامشخص'}) مجاز به ثبت‌نام در این دوره کمد نمی‌باشد.",
                    show_alert=True
                )
                return

        # Check active locker ownership (sync with pre-existing)
        existing_locker = await sync_user_with_preexisting_lockers(session, user_id, student_id_str)
        if not existing_locker:
            l_stmt = select(Locker).where(
                or_(
                    Locker.allocated_user_id == user_id,
                    Locker.allocated_partner_user_id == user_id
                ),
                Locker.status == "allocated"
            )
            existing_locker = (await session.execute(l_stmt)).scalars().first()

        if existing_locker:
            await callback.answer(f"⛔ شما در حال حاضر صاحب کمد شماره {existing_locker.locker_number} هستید و امکان ثبت‌نام مجدد ندارید.", show_alert=True)
            return

        # Check existing ACTIVE app in this period
        a_stmt = select(LockerApplication).where(
            or_(
                LockerApplication.user_id_1 == user_id,
                LockerApplication.user_id_2 == user_id
            ),
            LockerApplication.lottery_id == period.id,
            LockerApplication.status.in_(ACTIVE_BLOCKING_STATUSES)
        )
        a_res = await session.execute(a_stmt)
        if a_res.scalars().first():
            await callback.answer("شما در حال حاضر یک درخواست فعال در این دوره دارید.", show_alert=True)
            return

        # Clean up any old non-winning, rejected or cancelled records for this user in this period
        old_apps_stmt = select(LockerApplication).where(
            or_(
                LockerApplication.user_id_1 == user_id,
                LockerApplication.user_id_2 == user_id
            ),
            LockerApplication.lottery_id == period.id,
            LockerApplication.status.in_(INACTIVE_STATUSES)
        )
        old_apps = (await session.execute(old_apps_stmt)).scalars().all()
        for old_app in old_apps:
            await session.delete(old_app)

        app = LockerApplication(
            lottery_id=period.id,
            user_id_1=user_id,
            is_pair=False,
            weight=1,
            status="applied"
        )
        session.add(app)
        await session.commit()

    text = (
        "✅ **درخواست ثبت‌نام تکی شما با موفقیت ثبت شد.**\n\n"
        "▫️ ضریب شانس شما در قرعه‌کشی: ۱ سهم\n"
        "▫️ وضعیت: در انتظار اجرای قرعه‌کشی\n\n"
        "پس از پایان مهلت ثبت‌نام و برگزاری قرعه‌کشی توسط شورای صنفی، نتیجه از طریق همین ربات اعلام خواهد شد."
    )
    await callback.message.edit_text(text, parse_mode="Markdown")
    await callback.answer("ثبت‌نام با موفقیت انجام شد.")

@router.callback_query(F.data == "locker_type:pair")
async def cb_apply_pair_start(callback: CallbackQuery, state: FSMContext):
    """دریافت اطلاعات همگروهی برای ثبت‌نام دونفره"""
    await state.set_state(LockerApplyStates.waiting_for_partner_info)
    prompt = (
        "👥 **ثبت‌نام دونفره کمد (۲ برابر شانس قرعه‌کشی ⭐️)**\n\n"
        "لطفاً **شماره دانشجویی** یا **نام و نام خانوادگی همگروهی** خود را ارسال فرمایید:\n"
        "💡 توجه: همگروهی شما نباید دارای کمد فعال دیگری باشد."
    )
    await callback.message.answer(prompt, reply_markup=get_cancel_reply_keyboard(), parse_mode="Markdown")
    await callback.answer()

@router.message(LockerApplyStates.waiting_for_partner_info, F.text)
async def process_partner_info(message: Message, state: FSMContext):
    """پردازش و ثبت نهایی درخواست دونفره کمد"""
    text = message.text.strip()
    if text in ["❌ انصراف و بازگشت", "/cancel", "انصراف", "لغو", "🔙 بازگشت"]:
        await state.clear()
        await message.answer("فرآیند ثبت‌نام لغو شد.", reply_markup=get_main_menu_keyboard())
        return

    user_id = message.from_user.id

    async with async_session_factory() as session:
        # Get active lottery
        p_stmt = select(LockerLotteryPeriod).where(LockerLotteryPeriod.is_open == True).order_by(LockerLotteryPeriod.id.desc())
        p_res = await session.execute(p_stmt)
        period = p_res.scalars().first()

        if not period:
            await state.clear()
            await message.answer("مهلت ثبت‌نام به پایان رسیده است.", reply_markup=get_main_menu_keyboard())
            return

        # Check student entrance year restriction
        u_stmt = select(User).where(User.id == user_id)
        user = (await session.execute(u_stmt)).scalar_one_or_none()
        student_id_str = str(user.student_id).strip() if (user and user.student_id) else ""
        student_prefix = student_id_str[:3]

        if period.allowed_entrance_years and period.allowed_entrance_years.strip():
            if not student_prefix or not period.is_year_allowed(student_prefix):
                await state.clear()
                await message.answer(
                    f"⛔ با توجه به مصوبه شورا، ورودی شما ({student_prefix or 'نامشخص'}) مجاز به ثبت‌نام در این دوره کمد نمی‌باشد.",
                    reply_markup=get_main_menu_keyboard()
                )
                return

        # Check active locker ownership for user (sync with pre-existing)
        user_locker = await sync_user_with_preexisting_lockers(session, user_id, student_id_str)
        if not user_locker:
            l_stmt = select(Locker).where(
                or_(
                    Locker.allocated_user_id == user_id,
                    Locker.allocated_partner_user_id == user_id
                ),
                Locker.status == "allocated"
            )
            user_locker = (await session.execute(l_stmt)).scalars().first()

        if user_locker:
            await state.clear()
            await message.answer(
                f"⛔ شما در حال حاضر صاحب کمد شماره {user_locker.locker_number} هستید و امکان ثبت‌نام مجدد ندارید.",
                reply_markup=get_main_menu_keyboard()
            )
            return

        # Check if partner is registered in bot or match student ID
        partner_user = None
        fa_digits = "۰۱۲۳۴۵۶۷۸۹"
        en_digits = "0123456789"
        clean_partner_id = text.translate(str.maketrans(fa_digits, en_digits)).replace(" ", "")

        if clean_partner_id.isdigit():
            u_stmt = select(User).where(User.student_id == clean_partner_id)
            u_res = await session.execute(u_stmt)
            partner_user = u_res.scalars().first()

        # Prevent self-pairing
        if (partner_user and partner_user.id == user_id) or (clean_partner_id and clean_partner_id == student_id_str):
            await state.clear()
            await message.answer("شما نمی‌توانید خودتان را به عنوان همگروهی انتخاب فرمایید!", reply_markup=get_main_menu_keyboard())
            return

        # Check partner active locker (sync with pre-existing)
        partner_uid = partner_user.id if partner_user else 0
        partner_locker = await sync_user_with_preexisting_lockers(session, partner_uid, clean_partner_id)
        if not partner_locker and partner_user and partner_user.student_id:
            partner_locker = await sync_user_with_preexisting_lockers(session, partner_user.id, partner_user.student_id)

        if not partner_locker and partner_user:
            l_partner_stmt = select(Locker).where(
                or_(
                    Locker.allocated_user_id == partner_user.id,
                    Locker.allocated_partner_user_id == partner_user.id
                ),
                Locker.status == "allocated"
            )
            partner_locker = (await session.execute(l_partner_stmt)).scalars().first()

        if partner_locker:
            await state.clear()
            await message.answer(
                f"⛔ هم‌گروهی شما در حال حاضر صاحب کمد شماره {partner_locker.locker_number} است و امکان ثبت‌نام مجدد ندارد.",
                reply_markup=get_main_menu_keyboard()
            )
            return

        partner_prefix = clean_partner_id[:3] if clean_partner_id else (str(partner_user.student_id)[:3] if (partner_user and partner_user.student_id) else "")

        if period.allowed_entrance_years and period.allowed_entrance_years.strip():
            if not partner_prefix or not period.is_year_allowed(partner_prefix):
                await state.clear()
                await message.answer(
                    f"شماره دانشجویی همگروهی شما ({partner_prefix or 'نامعتبر'}) مجاز به ثبت‌نام در این دوره نمی‌باشد.",
                    reply_markup=get_main_menu_keyboard()
                )
                return

        # Check existing ACTIVE app for user or partner
        existing_conditions = [
            LockerApplication.user_id_1 == user_id,
            LockerApplication.user_id_2 == user_id
        ]
        if partner_user:
            existing_conditions.extend([
                LockerApplication.user_id_1 == partner_user.id,
                LockerApplication.user_id_2 == partner_user.id
            ])
        if clean_partner_id and clean_partner_id.isdigit():
            existing_conditions.append(LockerApplication.partner_student_id == clean_partner_id)

        existing_stmt = select(LockerApplication).where(
            or_(*existing_conditions),
            LockerApplication.lottery_id == period.id,
            LockerApplication.status.in_(ACTIVE_BLOCKING_STATUSES)
        )
        existing_app = (await session.execute(existing_stmt)).scalars().first()
        if existing_app:
            await state.clear()
            await message.answer(
                "شما یا همگروهی شما در حال حاضر یک درخواست فعال در این دوره دارید.",
                reply_markup=get_main_menu_keyboard()
            )
            return

        # Clean up any old non-winning, rejected or cancelled records for user or partner in this period
        inactive_stmt = select(LockerApplication).where(
            or_(*existing_conditions),
            LockerApplication.lottery_id == period.id,
            LockerApplication.status.in_(INACTIVE_STATUSES)
        )
        inactive_apps = (await session.execute(inactive_stmt)).scalars().all()
        for old_app in inactive_apps:
            await session.delete(old_app)

        app = LockerApplication(
            lottery_id=period.id,
            user_id_1=user_id,
            user_id_2=partner_user.id if partner_user else None,
            is_pair=True,
            partner_student_id=clean_partner_id if clean_partner_id.isdigit() else None,
            partner_full_name=partner_user.full_name if partner_user else text,
            weight=2, # Double chances!
            status="applied"
        )
        session.add(app)
        await session.commit()

    await state.clear()

    confirm_text = (
        "🎉 **ثبت‌نام دونفره شما با موفقیت ثبت شد!**\n\n"
        f"▫️ همگروهی ثبت‌شده: {partner_user.full_name if partner_user else text}\n"
        "⭐️ **ضریب شانس شما در قرعه‌کشی: ۲ برابر (۲ سهم)**\n"
        "▫️ وضعیت: در انتظار برگزاری قرعه‌کشی\n\n"
        "نتایج قرعه‌کشی پس از بسته شدن دوره به شما اطلاع‌رسانی خواهد شد."
    )
    await message.answer(confirm_text, reply_markup=get_main_menu_keyboard(), parse_mode="Markdown")

# =========================================================================
# Payment Receipt Submission Flow
# =========================================================================

@router.callback_query(F.data == "locker_upload_receipt")
async def cb_upload_receipt_start(callback: CallbackQuery, state: FSMContext):
    """ارسال فیش واریز کمد توسط برنده قرعه‌کشی"""
    user_id = callback.from_user.id

    async with async_session_factory() as session:
        stmt = (
            select(LockerApplication, LockerLotteryPeriod)
            .join(LockerLotteryPeriod, LockerApplication.lottery_id == LockerLotteryPeriod.id)
            .where(
                or_(
                    LockerApplication.user_id_1 == user_id,
                    LockerApplication.user_id_2 == user_id
                ),
                LockerApplication.status.in_(["winner", "winner_pending_payment"])
            )
            .order_by(LockerApplication.id.desc())
        )
        res = await session.execute(stmt)
        record = res.first()

        if not record:
            await callback.answer(
                "در حال حاضر درخواست برنده فعالی برای ارسال فیش ندارید.",
                show_alert=True
            )
            return

        app, period = record

    await state.update_data(app_id=app.id)
    await state.set_state(LockerReceiptStates.waiting_for_receipt_photo)

    cost_display = period.cost or period.cost_amount or settings.LOCKER_PRICE
    prompt = (
        f"💳 لطفاً مبلغ {cost_display} را به شماره کارت زیر واریز نمایید:\n\n"
        "🔹 شماره کارت:\n"
        f"`{period.card_number or settings.PAYMENT_CARD_NUMBER}`\n"
        f"🔹 به نام: {period.card_holder or settings.PAYMENT_CARD_OWNER}\n\n"
        "📸 سپس تصویر فیش واریزی خود را ارسال کنید."
    )
    await callback.message.answer(prompt, reply_markup=get_cancel_reply_keyboard(), parse_mode="Markdown")
    await callback.answer()

@router.message(LockerReceiptStates.waiting_for_receipt_photo, F.photo)
async def process_receipt_photo(message: Message, state: FSMContext, bot: Bot):
    """دریافت فیش واریز و ارسال به ادمین شورا جهت تأیید"""
    data = await state.get_data()
    app_id = data.get("app_id")
    photo_file_id = message.photo[-1].file_id
    user_id = message.from_user.id

    async with async_session_factory() as session:
        stmt = select(LockerApplication, User).join(User, LockerApplication.user_id_1 == User.id).where(LockerApplication.id == app_id)
        res = await session.execute(stmt)
        record = res.first()

        if not record:
            await state.clear()
            await message.answer("اطلاعات درخواست یافت نشد!", reply_markup=get_main_menu_keyboard())
            return

        app, user = record
        app.receipt_photo_file_id = photo_file_id
        app.status = "payment_submitted"
        await session.commit()

    await state.clear()

    await message.answer(
        "✅ **تصویر فیش واریز شما با موفقیت دریافت گردید.**\n\n"
        "فیش جهت تأیید و صدور شماره کمد برای مسئول امور کمدهای شورا ارسال شد. پس از بررسی، شماره کمد قطعی به شما اعلام می‌شود.",
        reply_markup=get_main_menu_keyboard(),
        parse_mode="Markdown"
    )

    # Notify Head Admins and Locker Sub-Admins
    admin_targets = settings.all_admin_ids

    student_name = user.full_name or "دانشجو"
    student_id = user.student_id or "-"

    admin_caption = (
        f"🔔 فیش واریزی جدید برای کمد توسط {student_name} ({student_id}) ارسال شد.\n\n"
        f"👥 نوع: {'دونفره' if app.is_pair else 'تکی'}\n"
        f"▫️ همگروهی: {app.partner_full_name or 'ندارد'}\n"
        f"🆔 شناسه درخواست: #{app.id}\n\n"
        "جهت بررسی و تأیید/رد فیش کلیک کنید:"
    )
    for target_admin_id in admin_targets:
        try:
            await bot.send_photo(
                chat_id=target_admin_id,
                photo=photo_file_id,
                caption=admin_caption,
                reply_markup=get_admin_receipt_approval_keyboard(app.id),
                parse_mode="Markdown"
            )
        except Exception as e:
            print(f"Error sending receipt to admin {target_admin_id}: {e}")

# =========================================================================
# Admin Receipt Approval Callback
# =========================================================================

@router.callback_query(F.data.startswith("locker_receipt_approve:") | F.data.startswith("approve_receipt:"))
async def cb_receipt_approve(callback: CallbackQuery, bot: Bot):
    """تأیید فیش و تخصیص شماره کمد به برنده"""
    if not is_admin_user(callback.from_user.id):
        await callback.answer("⚠️ شما دسترسی لازم برای این اقدام را ندارید.", show_alert=True)
        return
    app_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = (
            select(LockerApplication)
            .options(
                selectinload(LockerApplication.user),
                selectinload(LockerApplication.partner_user)
            )
            .where(LockerApplication.id == app_id)
        )
        res = await session.execute(stmt)
        app = res.scalars().first()

        if not app:
            await callback.answer("درخواست یافت نشد.", show_alert=True)
            return

        user = app.user
        wanted_cap = 2 if (app.is_pair or app.partner_student_id) else 1

        available_locker = None
        # Check if already reserved/allocated during lottery
        if app.allocated_locker_id:
            available_locker = (await session.execute(
                select(Locker).where(Locker.id == app.allocated_locker_id)
            )).scalars().first()

        # If not, strictly query available locker matching capacity
        if not available_locker:
            conds = get_available_lottery_lockers_conditions(capacity=wanted_cap)
            l_stmt = select(Locker).where(*conds).order_by(Locker.locker_number.asc())
            available_locker = (await session.execute(l_stmt)).scalars().first()

        if not available_locker:
            cap_title = "۲ نفره" if wanted_cap == 2 else "۱ نفره"
            await callback.answer(f"هیچ کمد خالی {cap_title} در سامانه برای تخصیص یافت نشد!", show_alert=True)
            return

        # Allocate locker
        available_locker.status = "allocated"
        available_locker.is_in_lottery = False
        available_locker.allocated_user_id = app.user_id_1
        available_locker.allocated_partner_user_id = app.user_id_2
        available_locker.key_settled = False

        app.status = "key_delivered"
        app.allocated_locker_id = available_locker.id

        await session.commit()

        locker_num = available_locker.locker_number
        locker_loc = available_locker.location or "دانشکده مهندسی پزشکی"

    result_note = f"\n\n✅ <b>تأیید شد.</b> کمد شماره <b>{locker_num}</b> به این متقاضی اختصاص یافت."
    try:
        if callback.message.caption:
            await callback.message.edit_caption(
                caption=f"{callback.message.caption}{result_note}",
                reply_markup=None,
                parse_mode="HTML"
            )
        elif callback.message.text:
            await callback.message.edit_text(
                text=f"{callback.message.text}{result_note}",
                reply_markup=None,
                parse_mode="HTML"
            )
    except Exception:
        try:
            plain_note = f"\n\n✅ تأیید شد. کمد شماره {locker_num} به این متقاضی اختصاص یافت."
            if callback.message.caption:
                await callback.message.edit_caption(caption=f"{callback.message.caption}{plain_note}", reply_markup=None)
            elif callback.message.text:
                await callback.message.edit_text(text=f"{callback.message.text}{plain_note}", reply_markup=None)
        except Exception:
            pass
    await callback.answer(f"کمد شماره {locker_num} با موفقیت تخصیص یافت.", show_alert=True)

    # Notify student
    student_msg = (
        "🎉 **تبریک! فیش واریز شما تأیید و کمد با موفقیت واگذار شد.**\n\n"
        f"🔐 **شماره کمد شما:** `{locker_num}`\n"
        f"📍 **موقعیت:** {locker_loc}\n\n"
        "🔑 لطفاً جهت دریافت کلید کمد و تحویل کارت دانشجویی، به دفتر شورای صنفی مراجعه فرمایید."
    )
    try:
        await bot.send_message(chat_id=app.user_id_1, text=student_msg, parse_mode="Markdown")
    except Exception as e:
        print(f"Error messaging student {app.user_id_1}: {e}")

    if app.user_id_2:
        try:
            await bot.send_message(chat_id=app.user_id_2, text=student_msg, parse_mode="Markdown")
        except Exception:
            pass

@router.callback_query(F.data.startswith("locker_receipt_reject:") | F.data.startswith("reject_receipt:"))
async def cb_receipt_reject(callback: CallbackQuery, bot: Bot):
    """رد فیش و انتقال فرصت به نفر اول لیست ذخیره"""
    if not is_admin_user(callback.from_user.id):
        await callback.answer("⚠️ شما دسترسی لازم برای این اقدام را ندارید.", show_alert=True)
        return
    app_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(LockerApplication).where(LockerApplication.id == app_id)
        res = await session.execute(stmt)
        app = res.scalars().first()

        if app:
            if app.status == "rejected":
                await callback.answer("این فیش قبلاً رد شده است.", show_alert=True)
                return

            app.status = "rejected"
            period_id = app.lottery_id
            user_id_1 = app.user_id_1
            user_id_2 = app.user_id_2

            await session.commit()

            # Promote next reserve if applicable
            if period_id:
                await promote_first_reserve_candidate(bot, session, period_id)

    reject_note = "\n\n❌ <b>فیش رد شد.</b> فرصت به نفر بعدی لیست ذخیره انتقال یافت."
    try:
        if callback.message.caption:
            await callback.message.edit_caption(
                caption=f"{callback.message.caption}{reject_note}",
                reply_markup=None,
                parse_mode="HTML"
            )
        elif callback.message.text:
            await callback.message.edit_text(
                text=f"{callback.message.text}{reject_note}",
                reply_markup=None,
                parse_mode="HTML"
            )
    except Exception:
        try:
            plain_reject = "\n\n❌ فیش رد شد. فرصت به نفر بعدی لیست ذخیره انتقال یافت."
            if callback.message.caption:
                await callback.message.edit_caption(caption=f"{callback.message.caption}{plain_reject}", reply_markup=None)
            elif callback.message.text:
                await callback.message.edit_text(text=f"{callback.message.text}{plain_reject}", reply_markup=None)
        except Exception:
            pass
    await callback.answer("فیش رد شد و فرصت به نفر ذخیره انتقال یافت.", show_alert=True)

    reject_msg = (
        "❌ **رد فیش واریزی کمد**\n\n"
        "دانشجوی گرامی، فیش ارسالی شما مورد تأیید قرار نگرفت یا مهلت واریز به پایان رسیده بود.\n"
        "فرصت کمد به اعضای لیست ذخیره منتقل گردید."
    )
    if app:
        try:
            await bot.send_message(chat_id=user_id_1, text=reject_msg, parse_mode="Markdown")
        except Exception as e:
            print(f"Error messaging rejected candidate {user_id_1}: {e}")

        if user_id_2:
            try:
                await bot.send_message(chat_id=user_id_2, text=reject_msg, parse_mode="Markdown")
            except Exception:
                pass

@router.callback_query(F.data == "locker_rules")
async def cb_locker_rules(callback: CallbackQuery):
    """قوانین و ضوابط واگذاری کمد"""
    rules_text = (
        "ℹ️ **آیین‌نامه و قوانین واگذاری کمدهای دانشجویی:**\n\n"
        "۱. کمدها صرفاً به دانشجویان فعال دانشکده مهندسی پزشکی واگذار می‌گردد.\n"
        "۲. جهت گسترش عدالت و بهره‌مندی حداکثری، ثبت‌نام‌های دونفره شانس برنده شدن ۲ برابری در قرعه‌کشی دارند.\n"
        "۳. پس از اعلام نتایج، برندگان ۴۸ ساعت مهلت دارند نسبت به پرداخت هزینه اجاره (۲۳۰,۰۰۰ تومان) و ارسال فیش اقدام نمایند؛ در غیر این صورت کمد به اعضای لیست ذخیره اختصاص می‌یابد.\n"
        "۴. در پایان هر ترم تحصیلی، تحویل کلید و تسویه حساب با شورا الزامی است."
    )
    await callback.message.answer(rules_text, parse_mode="Markdown")
    await callback.answer()

async def process_locker_settlement(user_id: int, reply_func, bot: Bot, answer_func=None):
    async with async_session_factory() as session:
        stmt = (
            select(LockerApplication)
            .options(
                selectinload(LockerApplication.user),
                selectinload(LockerApplication.partner_user),
                selectinload(LockerApplication.locker)
            )
            .where(
                or_(
                    LockerApplication.user_id_1 == user_id,
                    LockerApplication.user_id_2 == user_id
                )
            )
            .order_by(LockerApplication.id.desc())
        )
        res = await session.execute(stmt)
        apps = res.scalars().all()

        app = apps[0] if apps else None

        # Check if user has an allocated locker directly in lockers table
        l_stmt = select(Locker).where(
            or_(
                Locker.allocated_user_id == user_id,
                Locker.allocated_partner_user_id == user_id
            )
        )
        lk = (await session.execute(l_stmt)).scalars().first()

        if not app and not lk:
            msg = "❌ شما در حال حاضر کمد فعالی ندارید."
            if answer_func:
                await answer_func(msg, show_alert=True)
            else:
                await reply_func(msg)
            return

        if not app:
            app = LockerApplication(
                user_id_1=user_id,
                allocated_locker_id=lk.id if lk else None,
                status="settlement_requested"
            )
            session.add(app)
        else:
            app.status = "settlement_requested"
            if lk and not app.allocated_locker_id:
                app.allocated_locker_id = lk.id

        user = app.user
        if not user:
            u_stmt = select(User).where(User.id == user_id)
            user = (await session.execute(u_stmt)).scalars().first()

        locker_num = None
        if app.locker:
            locker_num = app.locker.locker_number
        elif lk:
            locker_num = lk.locker_number
        elif app.allocated_locker_id:
            lk_rec = (await session.execute(select(Locker).where(Locker.id == app.allocated_locker_id))).scalars().first()
            if lk_rec:
                locker_num = lk_rec.locker_number

        locker_num_str = str(locker_num or "نامشخص")
        await session.commit()

    await reply_func(
        "✅ درخواست تسویه کمد شما ثبت شد. به زودی زمان مراجعه حضوری جهت تحویل کلید به شما اطلاع‌رسانی می‌شود."
    )
    if answer_func:
        await answer_func("درخواست تسویه ثبت شد.")

    user_name = user.full_name if user else "نامشخص"
    user_sid = user.student_id if user else "-"
    admin_alert = f"🔔 دانشجو {user_name} ({user_sid}) درخواست تسویه کمد شماره {locker_num_str} را ثبت کرد."
    for target_admin_id in settings.admin_id_list:
        try:
            await bot.send_message(
                chat_id=target_admin_id,
                text=admin_alert
            )
        except Exception as e:
            print(f"Error alerting admin of locker settlement: {e}")

@router.callback_query(F.data.startswith("locker_settlement_request") | F.data.startswith("locker_settle"))
async def cb_locker_settlement_request(callback: CallbackQuery, bot: Bot):
    """ثبت درخواست تسویه کمد توسط دانشجو"""
    await process_locker_settlement(
        user_id=callback.from_user.id,
        reply_func=callback.message.answer,
        bot=bot,
        answer_func=callback.answer
    )

@router.message(F.text.contains("تسویه کمد"))
async def msg_locker_settlement_request(message: Message, bot: Bot):
    """ثبت درخواست تسویه کمد از طریق پیام یا دکمه متنی"""
    await process_locker_settlement(
        user_id=message.from_user.id,
        reply_func=message.answer,
        bot=bot
    )

@router.callback_query(F.data == "locker_status")
async def cb_locker_status(callback: CallbackQuery):
    """پیگیری وضعیت درخواست کمد یا نمایش اطلاعات کمد فعال توسط دانشجو"""
    user_id = callback.from_user.id
    async with async_session_factory() as session:
        # Check user and sync pre-existing locker
        u_stmt = select(User).where(User.id == user_id)
        user = (await session.execute(u_stmt)).scalars().first()

        active_locker = None
        if user and user.student_id:
            active_locker = await sync_user_with_preexisting_lockers(session, user_id, user.student_id)

        if not active_locker:
            l_stmt = select(Locker).where(
                or_(
                    Locker.allocated_user_id == user_id,
                    Locker.allocated_partner_user_id == user_id
                ),
                Locker.status == "allocated"
            )
            active_locker = (await session.execute(l_stmt)).scalars().first()

        stmt = (
            select(LockerApplication)
            .options(
                selectinload(LockerApplication.user),
                selectinload(LockerApplication.partner_user)
            )
            .where(
                or_(
                    LockerApplication.user_id_1 == user_id,
                    LockerApplication.user_id_2 == user_id
                )
            )
            .order_by(LockerApplication.id.desc())
        )
        res = await session.execute(stmt)
        app = res.scalars().first()

    if not app and not active_locker:
        await callback.answer("هیچ درخواست یا کمد فعالی برای شما ثبت نشده است.", show_alert=True)
        return

    if active_locker and not app:
        msg = (
            "🚪 <b>کمد من</b>\n\n"
            f"▫️ <b>شماره کمد:</b> {active_locker.locker_number}\n"
            f"▫️ <b>طبقه:</b> {active_locker.floor}\n"
            f"▫️ <b>موقعیت:</b> {active_locker.location}\n"
            f"▫️ <b>وضعیت کلید:</b> {'تسویه شده' if active_locker.key_settled else 'در اختیار دانشجو'}\n"
        )
        if active_locker.capacity == 2:
            msg += "▫️ <b>نوع کمد:</b> مشترک (دونفره)\n"
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔑 درخواست تسویه کمد و عودت کلید", callback_data="locker_settlement_request")],
            [InlineKeyboardButton(text="🔙 بازگشت به منوی کمدها", callback_data="open_lockers_menu")]
        ])
        await callback.message.answer(msg, reply_markup=kb, parse_mode="HTML")
        await callback.answer()
        return

    status_fa = {
        'applied': '⏳ در انتظار برگزاری قرعه‌کشی',
        'pending': '⏳ در انتظار برگزاری قرعه‌کشی',
        'winner_pending_payment': '🎉 برنده قرعه‌کشی (در انتظار واریز هزینه و ارسال فیش)',
        'winner': '🎉 برنده قرعه‌کشی (در انتظار واریز هزینه و ارسال فیش)',
        'payment_submitted': '💳 فیش ارسال شده (در حال بررسی توسط شورا)',
        'payment_pending': '💳 فیش ارسال شده (در حال بررسی توسط شورا)',
        'reserve': f'ℹ️ در لیست ذخیره (رتبه اولویت: {app.reserve_rank or app.lottery_rank or "-"})',
        'key_delivered': '🔑 کلید تحویل داده شده است ✅',
        'allocated': '✅ کمد با موفقیت تخصیص یافته است',
        'settlement_requested': '🔑 درخواست تسویه ثبت شده (در انتظار تعیین زمان تحویل کلید)',
        'settled': '✅ کمد با موفقیت تسویه و تحویل گرفته شد',
        'rejected': '❌ درخواست رد شده',
        'lost': '❌ برنده نشده در قرعه‌کشی',
        'cancelled': '🚫 درخواست لغو شده',
        'deleted': '🗑️ درخواست حذف شده'
    }

    u1 = app.user
    u2 = app.partner_user
    u1_name = u1.full_name if u1 else "نامشخص"
    u1_sid = u1.student_id if u1 else "-"
    date_str = app.created_at.strftime("%Y/%m/%d %H:%M") if app.created_at else "-"

    msg = (
        f"📊 <b>وضعیت درخواست کمد دانشجویی</b>\n\n"
        f"▫️ <b>نوع ثبت‌نام:</b> {'دونفره (۲ برابر شانس)' if app.is_pair else 'تکی'}\n"
        f"▫️ <b>سرگروه:</b> {html.escape(u1_name)} (<code>{u1_sid}</code>)\n"
    )
    if app.is_pair or u2 or app.partner_student_id:
        u2_name = u2.full_name if u2 else (app.partner_full_name or "هم‌گروهی")
        u2_sid = u2.student_id if u2 else (app.partner_student_id or "-")
        msg += f"▫️ <b>هم‌گروهی:</b> {html.escape(u2_name)} (<code>{u2_sid}</code>)\n"

    msg += (
        f"▫️ <b>وضعیت فعلی:</b> {status_fa.get(app.status, app.status)}\n"
        f"▫️ <b>تاریخ ثبت‌نام:</b> {date_str}\n"
    )

    await callback.message.answer(msg, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.startswith("locker_applicants"))
async def cb_locker_applicants_forward(callback: CallbackQuery):
    """نمایش متقاضیان در انتظار قرعه‌کشی برای دسترسی از ماژول کمدها"""
    applicant_statuses = ['applied', 'pending']
    async with async_session_factory() as session:
        stmt = (
            select(LockerApplication)
            .options(
                selectinload(LockerApplication.user),
                selectinload(LockerApplication.partner_user)
            )
            .where(LockerApplication.status.in_(applicant_statuses))
            .order_by(LockerApplication.id.desc())
        )
        res = await session.execute(stmt)
        all_apps = res.scalars().all()

    if not all_apps:
        await callback.message.answer("ℹ️ هیچ متقاضی جدید یا در انتظار قرعه‌کشی کمد در سامانه وجود ندارد.")
        await callback.answer()
        return

    status_fa = {
        'applied': 'در انتظار قرعه‌کشی',
        'pending': 'در انتظار قرعه‌کشی'
    }

    text_lines = [
        f"👥 <b>فهرست متقاضیان کمد (در انتظار قرعه‌کشی)</b> (مجموع: {len(all_apps)} نفر)\n"
    ]
    for idx, app in enumerate(all_apps[:10], start=1):
        u1 = app.user
        u2 = app.partner_user
        u1_name = u1.full_name if u1 else "نامشخص"
        u1_sid = u1.student_id if u1 else "-"
        st_text = status_fa.get(app.status, app.status)
        date_str = app.created_at.strftime("%Y/%m/%d %H:%M") if app.created_at else "-"

        item = f"<b>{idx}. سرگروه:</b> {html.escape(u1_name)} (<code>{u1_sid}</code>)"
        if app.is_pair or u2 or app.partner_student_id:
            u2_name = u2.full_name if u2 else (app.partner_full_name or "هم‌گروهی")
            u2_sid = u2.student_id if u2 else (app.partner_student_id or "-")
            item += f" | <b>نفر دوم:</b> {html.escape(u2_name)} (<code>{u2_sid}</code>)"
        item += f"\n   📌 <b>وضعیت:</b> {st_text} | <b>تاریخ:</b> {date_str}"
        text_lines.append(item)

    await callback.message.answer("\n\n".join(text_lines), parse_mode="HTML")
    await callback.answer()

