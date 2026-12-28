import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

"""
Sports Committee Module Handler.
Handles sports events, sessions, volunteer registration, receipt submissions,
and admin session/participant management.
"""
import html
from datetime import datetime, timezone
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func, delete
from database.db import async_session_factory
from database.models import User, SportsSession, SportsRegistration
from keyboards.keyboards import (
    get_sports_student_main_keyboard,
    get_sports_session_details_keyboard,
    get_admin_sports_subpanel_keyboard,
    get_admin_panel_keyboard,
    get_cancel_reply_keyboard,
    get_main_menu_keyboard
)
from config import settings

router = Router()

class SportsUserStates(StatesGroup):
    waiting_for_receipt = State()

class SportsAdminStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_desc = State()
    waiting_for_capacity = State()
    waiting_for_cost = State()

# =========================================================================
# STUDENT SIDE HANDLERS
# =========================================================================

@router.message(F.text == "⚽️ رویدادها و سانس‌های ورزشی")
async def student_sports_entry(message: Message, state: FSMContext):
    await state.clear()
    async with async_session_factory() as session:
        res = await session.execute(select(User).where(User.id == message.from_user.id))
        user = res.scalar_one_or_none()
        if not user or not user.is_verified:
            await message.answer(
                "⚠️ <b>عدم دسترسی به بخش ورزش</b>\n\n"
                "جهت ثبت‌نام در رویدادها و سانس‌های ورزشی دانشکده، ابتدا باید مدرک دانشجویی شما تأیید شده باشد.",
                parse_mode="HTML"
            )
            return

        res_sessions = await session.execute(
            select(SportsSession).where(SportsSession.is_active == True).order_by(SportsSession.id.desc())
        )
        sessions = res_sessions.scalars().all()

    if not sessions:
        await message.answer(
            "⚽️ <b>امور ورزش و رویدادهای دانشکده مهندسی پزشکی</b>\n\n"
            "در حال حاضر سانس یا رویداد فعالی برای ثبت‌نام باز نیست. به محض تعریف سانس جدید، از طریق کانال شورا اطلاع‌رسانی خواهد شد.",
            parse_mode="HTML"
        )
        return

    text = (
        "⚽️ <b>رویدادها و سانس‌های ورزشی دانشکده</b>\n\n"
        "برای مشاهده جزئیات هر سانس، ظرفیت و ثبت‌نام، روی نام سانس مورد نظر کلیک نمایید:"
    )
    await message.answer(text, reply_markup=get_sports_student_main_keyboard(sessions), parse_mode="HTML")

@router.callback_query(F.data == "sports_student_home")
async def student_sports_home_cb(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    async with async_session_factory() as session:
        res_sessions = await session.execute(
            select(SportsSession).where(SportsSession.is_active == True).order_by(SportsSession.id.desc())
        )
        sessions = res_sessions.scalars().all()

    if not sessions:
        await callback.message.edit_text(
            "⚽️ در حال حاضر رویداد ورزشی فعالی ثبت نشده است.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت به منوی اصلی", callback_data="back_to_main_menu")]])
        )
        return

    text = "⚽️ <b>رویدادها و سانس‌های ورزشی دانشکده</b>\n\nیک سانس را انتخاب نمایید:"
    await callback.message.edit_text(text, reply_markup=get_sports_student_main_keyboard(sessions), parse_mode="HTML")

@router.callback_query(F.data.startswith("sports_view:"))
async def student_sports_view_session(callback: CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        res = await session.execute(select(SportsSession).where(SportsSession.id == session_id))
        s_obj = res.scalar_one_or_none()
        if not s_obj:
            await callback.answer("رویداد یافت نشد.", show_alert=True)
            return

        # Check total applicants
        count_res = await session.execute(
            select(func.count(SportsRegistration.id)).where(SportsRegistration.session_id == session_id)
        )
        app_count = count_res.scalar() or 0

        # Check this user status
        reg_res = await session.execute(
            select(SportsRegistration).where(
                SportsRegistration.session_id == session_id,
                SportsRegistration.user_id == callback.from_user.id
            )
        )
        my_reg = reg_res.scalar_one_or_none()

    status_persian = {
        None: "ثبت‌نام نکرده‌اید",
        "applied": "ثبت‌نام اولیه انجام شد (در انتظار انتخاب داوطلبان)",
        "approved_pending_payment": "پذیرش مرحله اول - در انتظار واریز و ارسال فیش",
        "payment_submitted": "فیش ارسال شده (در حال بررسی توسط شورا)",
        "finalized": "ثبت‌نام قطعی و نهایی شده است ✅",
        "rejected": "رد شده"
    }

    cost_str = f"{s_obj.cost:,} تومان" if s_obj.cost and s_obj.cost > 0 else "رایگان"
    user_status = my_reg.status if my_reg else None

    msg_text = (
        f"⚽️ <b>{html.escape(s_obj.title)}</b>\n\n"
        f"📝 <b>توضیحات:</b> {html.escape(s_obj.description or 'ندارد')}\n"
        f"👥 <b>ظرفیت:</b> {s_obj.capacity or 'نامحدود'} نفر\n"
        f"📊 <b>تعداد متقاضیان:</b> {app_count} نفر\n"
        f"💰 <b>هزینه:</b> {cost_str}\n"
        f"📌 <b>وضعیت شما:</b> {status_persian.get(user_status, user_status)}\n"
    )

    kb = get_sports_session_details_keyboard(
        session_id=s_obj.id,
        user_status=user_status,
        has_cost=(s_obj.cost is not None and s_obj.cost > 0)
    )
    await callback.message.edit_text(msg_text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("sports_reg:"))
async def student_sports_register(callback: CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        user_res = await session.execute(select(User).where(User.id == callback.from_user.id))
        user = user_res.scalar_one_or_none()
        if not user or not user.is_verified:
            await callback.answer("ابتدا باید هویت دانشجویی شما تأیید شده باشد.", show_alert=True)
            return

        s_res = await session.execute(select(SportsSession).where(SportsSession.id == session_id))
        s_obj = s_res.scalar_one_or_none()
        if not s_obj or not s_obj.is_active:
            await callback.answer("این رویداد فعال نیست.", show_alert=True)
            return

        # Check existing
        reg_res = await session.execute(
            select(SportsRegistration).where(
                SportsRegistration.session_id == session_id,
                SportsRegistration.user_id == user.id
            )
        )
        if reg_res.scalar_one_or_none():
            await callback.answer("شما قبلاً در این رویداد ثبت‌نام کرده‌اید.", show_alert=True)
            return

        new_reg = SportsRegistration(
            session_id=session_id,
            user_id=user.id,
            status="applied"
        )
        session.add(new_reg)
        await session.commit()

    await callback.answer("✅ ثبت‌نام اولیه شما با موفقیت ثبت شد.", show_alert=True)
    # Refresh view
    await student_sports_view_session(callback)

@router.callback_query(F.data.startswith("sports_upload_receipt:"))
async def student_sports_start_upload(callback: CallbackQuery, state: FSMContext):
    session_id = int(callback.data.split(":")[1])
    await state.update_data(sports_session_id=session_id)
    await state.set_state(SportsUserStates.waiting_for_receipt)

    await callback.message.answer(
        "💳 <b>ارسال فیش واریز سانس ورزشی</b>\n\n"
        "لطفاً تصویر فیش واریزی خود را به صورت عکس ارسال نمایید.\n"
        "در صورت انصراف دکمه «🔙 بازگشت» را بزنید.",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(SportsUserStates.waiting_for_receipt, F.photo)
async def student_sports_save_receipt(message: Message, state: FSMContext, bot: Bot):
    photo_file_id = message.photo[-1].file_id
    data = await state.get_data()
    session_id = data.get("sports_session_id")

    async with async_session_factory() as session:
        reg_res = await session.execute(
            select(SportsRegistration).where(
                SportsRegistration.session_id == session_id,
                SportsRegistration.user_id == message.from_user.id
            )
        )
        reg = reg_res.scalar_one_or_none()
        if not reg:
            await state.clear()
            await message.answer("ثبت‌نام یافت نشد.", reply_markup=get_main_menu_keyboard(False))
            return

        reg.receipt_file_id = photo_file_id
        reg.status = "payment_submitted"

        s_res = await session.execute(select(SportsSession).where(SportsSession.id == session_id))
        s_obj = s_res.scalar_one_or_none()
        session_title = s_obj.title if s_obj else "سانس ورزشی"

        u_res = await session.execute(select(User).where(User.id == message.from_user.id))
        u_obj = u_res.scalar_one_or_none()
        student_info = f"{u_obj.full_name} ({u_obj.student_id})" if u_obj else str(message.from_user.id)

        await session.commit()

    await state.clear()
    await message.answer(
        "✅ <b>فیش واریزی شما ثبت شد!</b>\n\n"
        "فیش واریزی شما برای مسئول ورزش شورا ارسال گردید و پس از تأیید، وضعیت ثبت‌نام شما نهایی خواهد شد.",
        reply_markup=get_main_menu_keyboard(False),
        parse_mode="HTML"
    )

    # Notify admins
    for target_admin_id in settings.admin_id_list:
        try:
            admin_kb = InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ تأیید فیش و ثبت نهایی", callback_data=f"admin_sports_approve_pay:{reg.id}"),
                    InlineKeyboardButton(text="❌ رد فیش", callback_data=f"admin_sports_reject_pay:{reg.id}")
                ]
            ])
            await bot.send_photo(
                chat_id=target_admin_id,
                photo=photo_file_id,
                caption=(
                    f"⚽️ <b>فیش واریزی رویداد ورزشی جدید</b>\n\n"
                    f"👤 <b>دانشجو:</b> {student_info}\n"
                    f"🏟 <b>رویداد:</b> {session_title}\n"
                    f"🆔 شناسه ثبت‌نام: {reg.id}"
                ),
                reply_markup=admin_kb,
                parse_mode="HTML"
            )
        except Exception:
            pass

@router.callback_query(F.data == "sports_my_status")
async def student_sports_my_status(callback: CallbackQuery):
    async with async_session_factory() as session:
        res = await session.execute(
            select(SportsRegistration, SportsSession)
            .join(SportsSession, SportsRegistration.session_id == SportsSession.id)
            .where(SportsRegistration.user_id == callback.from_user.id)
            .order_by(SportsRegistration.id.desc())
        )
        rows = res.all()

    if not rows:
        await callback.answer("شما در هیچ سانس ورزشی ثبت‌نام نکرده‌اید.", show_alert=True)
        return

    status_persian = {
        "applied": "ثبت‌نام اولیه",
        "approved_pending_payment": "تأیید مرحله اول (نیاز به واریز فیش)",
        "payment_submitted": "فیش ارسال شده (در انتظار بررسی)",
        "finalized": "ثبت‌نام قطعی ✅",
        "rejected": "رد شده ❌"
    }

    text = "📋 <b>وضعیت ثبت‌نام‌های ورزشی شما:</b>\n\n"
    for reg, s_obj in rows:
        st = status_persian.get(reg.status, reg.status)
        text += f"▫️ <b>{html.escape(s_obj.title)}</b>\nوضعیت: <b>{st}</b>\n\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 بازگشت به لیست سانس‌ها", callback_data="sports_student_home")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")

# =========================================================================
# ADMIN SIDE HANDLERS (SUBPANEL SPORTS)
# =========================================================================

@router.callback_query(F.data == "admin_subpanel_sports")
async def admin_subpanel_sports_handler(callback: CallbackQuery, state: FSMContext):
    if not settings.is_head_admin(callback.from_user.id):
        if settings.is_locker_admin(callback.from_user.id):
            await callback.answer("⛔ شما تنها به بخشهای احراز هویت و کمدها دسترسی دارید.", show_alert=True)
            return
        await callback.answer("عدم دسترسی.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(
        "⚽️ <b>پنل مدیریت انجمن ورزش</b>\n\n"
        "از گزینه‌های زیر برای ایجاد رویداد ورزشی، بررسی متقاضیان و تأیید فیش‌های واریزی استفاده فرمایید:",
        reply_markup=get_admin_sports_subpanel_keyboard(),
        parse_mode="HTML"
    )

@router.callback_query(F.data == "admin_sports_create")
async def admin_sports_create_start(callback: CallbackQuery, state: FSMContext):
    if not settings.is_head_admin(callback.from_user.id):
        return
    await state.set_state(SportsAdminStates.waiting_for_title)
    await callback.message.answer(
        "➕ <b>ایجاد رویداد / سانس ورزشی جدید</b>\n\n"
        "لطفاً عنوان رویداد را وارد نمایید (مثال: فوتسال دوشنبه‌ها ساعت ۱۸):",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(SportsAdminStates.waiting_for_title, F.text)
async def admin_sports_title_step(message: Message, state: FSMContext):
    await state.update_data(title=message.text.strip())
    await state.set_state(SportsAdminStates.waiting_for_desc)
    await message.answer("لطفاً توضیحات سانس (مکان، تاریخ برگزاری، ملزومات):", reply_markup=get_cancel_reply_keyboard())

@router.message(SportsAdminStates.waiting_for_desc, F.text)
async def admin_sports_desc_step(message: Message, state: FSMContext):
    await state.update_data(description=message.text.strip())
    await state.set_state(SportsAdminStates.waiting_for_capacity)
    await message.answer("ظرفیت سانس (یک عدد صحیح وارد کنید، مثلاً 14):", reply_markup=get_cancel_reply_keyboard())

@router.message(SportsAdminStates.waiting_for_capacity, F.text)
async def admin_sports_capacity_step(message: Message, state: FSMContext):
    try:
        cap = int(message.text.strip())
    except ValueError:
        await message.answer("لطفاً یک عدد صحیح معتبر وارد کنید:")
        return
    await state.update_data(capacity=cap)
    await state.set_state(SportsAdminStates.waiting_for_cost)
    await message.answer("هزینه سانس به تومان (برای سانس رایگان عدد 0 را وارد کنید):", reply_markup=get_cancel_reply_keyboard())

@router.message(SportsAdminStates.waiting_for_cost, F.text)
async def admin_sports_cost_step(message: Message, state: FSMContext):
    clean_val = message.text.replace(",", "").replace("،", "").strip()
    try:
        cost = int(clean_val)
    except ValueError:
        await message.answer("لطفاً مبلغ معتبر به تومان وارد کنید:")
        return

    data = await state.get_data()
    async with async_session_factory() as session:
        new_session = SportsSession(
            title=data["title"],
            description=data["description"],
            capacity=data["capacity"],
            cost=cost,
            is_active=True
        )
        session.add(new_session)
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ <b>رویداد ورزشی «{html.escape(data['title'])}» با موفقیت ایجاد شد!</b>",
        reply_markup=get_admin_panel_keyboard(),
        parse_mode="HTML"
    )

@router.callback_query(F.data.startswith("admin_sports_list:"))
async def admin_sports_list_handler(callback: CallbackQuery):
    if not settings.is_head_admin(callback.from_user.id):
        return
    async with async_session_factory() as session:
        res = await session.execute(select(SportsSession).order_by(SportsSession.id.desc()))
        sessions = res.scalars().all()

    if not sessions:
        await callback.answer("هیچ رویدادی ثبت نشده است.", show_alert=True)
        return

    buttons = []
    for s in sessions:
        st_icon = "🟢" if s.is_active else "🔴"
        buttons.append([InlineKeyboardButton(text=f"{st_icon} {s.title} ({s.capacity} نفر)", callback_data=f"admin_sports_manage:{s.id}")])

    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل ورزش", callback_data="admin_subpanel_sports")])
    await callback.message.edit_text(
        "📋 <b>فهرست کلیه رویدادهای ورزشی:</b>\nجهت مدیریت شرکت‌کنندگان یا تغییر وضعیت روی سانس کلیک نمایید:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML"
    )

@router.callback_query(F.data.startswith("admin_sports_manage:"))
async def admin_sports_manage_single(callback: CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        s_res = await session.execute(select(SportsSession).where(SportsSession.id == session_id))
        s_obj = s_res.scalar_one_or_none()
        if not s_obj:
            await callback.answer("یافت نشد.", show_alert=True)
            return

        regs_res = await session.execute(
            select(SportsRegistration, User)
            .join(User, SportsRegistration.user_id == User.id)
            .where(SportsRegistration.session_id == session_id)
        )
        regs = regs_res.all()

    txt = (
        f"🏟 <b>مدیریت سانس: {html.escape(s_obj.title)}</b>\n"
        f"ظرفیت: {s_obj.capacity} | متقاضیان: {len(regs)}\n"
        f"وضعیت سانس: {'فعال 🟢' if s_obj.is_active else 'غیرفعال 🔴'}\n\n"
        f"<b>لیست داوطلبان و وضعیت:</b>\n"
    )
    for reg, u in regs[:15]:
        txt += f"• {html.escape(u.full_name or '')} ({u.student_id}): <b>{reg.status}</b>\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 تغییر وضعیت فعال/غیرفعال", callback_data=f"admin_sports_toggle:{s_obj.id}")],
        [InlineKeyboardButton(text="🗑 حذف رویداد", callback_data=f"admin_sports_del:{s_obj.id}")],
        [InlineKeyboardButton(text="🔙 بازگشت به لیست", callback_data="admin_sports_list:1")]
    ])
    await callback.message.edit_text(txt, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("admin_sports_toggle:"))
async def admin_sports_toggle(callback: CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        s_res = await session.execute(select(SportsSession).where(SportsSession.id == session_id))
        s_obj = s_res.scalar_one_or_none()
        if s_obj:
            s_obj.is_active = not s_obj.is_active
            await session.commit()
    await callback.answer("وضعیت تغییر یافت.")
    await admin_sports_manage_single(callback)

@router.callback_query(F.data.startswith("admin_sports_del:"))
async def admin_sports_del(callback: CallbackQuery):
    session_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        await session.execute(delete(SportsSession).where(SportsSession.id == session_id))
        await session.commit()
    await callback.answer("رویداد حذف شد.", show_alert=True)
    await admin_sports_list_handler(callback)

@router.callback_query(F.data.startswith("admin_sports_approve_pay:"))
async def admin_sports_approve_pay(callback: CallbackQuery, bot: Bot):
    reg_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        reg_res = await session.execute(select(SportsRegistration).where(SportsRegistration.id == reg_id))
        reg = reg_res.scalar_one_or_none()
        if reg:
            reg.status = "finalized"
            user_id = reg.user_id
            await session.commit()
            try:
                await bot.send_message(
                    chat_id=user_id,
                    text="🎉 <b>تبریک! فیش واریزی شما تأیید شد و ثبت‌نام ورزشی شما نهایی گردید.</b>",
                    parse_mode="HTML"
                )
            except Exception:
                pass
    await callback.message.edit_caption(
        caption=(callback.message.caption or "") + "\n\n✅ <b>تأیید شد و ثبت نهایی گردید.</b>",
        parse_mode="HTML"
    )
    await callback.answer("تأیید شد.")

@router.callback_query(F.data.startswith("admin_sports_reject_pay:"))
async def admin_sports_reject_pay(callback: CallbackQuery, bot: Bot):
    reg_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        reg_res = await session.execute(select(SportsRegistration).where(SportsRegistration.id == reg_id))
        reg = reg_res.scalar_one_or_none()
        if reg:
            reg.status = "rejected"
            user_id = reg.user_id
            await session.commit()
            try:
                await bot.send_message(
                    chat_id=user_id,
                    text="❌ <b>متأسفانه فیش واریزی شما برای سانس ورزشی تأیید نشد.</b>\nجهت بررسی با شورا در ارتباط باشید.",
                    parse_mode="HTML"
                )
            except Exception:
                pass
    await callback.message.edit_caption(
        caption=(callback.message.caption or "") + "\n\n❌ <b>فیش رد شد.</b>",
        parse_mode="HTML"
    )
    await callback.answer("رد شد.")
