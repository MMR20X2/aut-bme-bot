import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

"""
Council Admin & Modular Management Panel Handler.
Divided into 4 dedicated Sub-Panels + Settlement & Broadcast:
1. 📚 Library Management (List books [🟢|🟡|🔒], edit, attach/delete PDF, delete book, handover schedule)
2. 🚪 Locker Management (Add locker, stats, toggle registration, lottery, manual allocation, Excel export)
3. 📑 Professors & Pamphlets Management (List all, edit course/prof, replace PDF, delete pamphlet, add pamphlet)
4. 👥 User Verification & Management (Bug #7 fix, approved users list, search, edit, delete with cleanup)
5. 🔍 Comprehensive Settlement & Inquiry (Itemized returns)
6. 📢 Broadcast Announcement
"""
import html
import math
from datetime import datetime, timezone
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, BufferedInputFile, InlineKeyboardMarkup, InlineKeyboardButton, Document
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from database.db import async_session_factory, async_session
from database.models import (
    User, Book, BookLoan, Locker, LockerLotteryPeriod, LockerApplication, Pamphlet,
    is_global_borrowing_enabled, set_global_borrowing_enabled
)
from keyboards.keyboards import (
    get_admin_panel_keyboard,
    get_admin_main_keyboard,
    LOCKER_AUTH_ADMIN_ID,
    get_admin_library_subpanel_keyboard,
    get_admin_lockers_subpanel_keyboard,
    get_admin_locker_details_keyboard,
    get_edit_locker_owner_prompt_keyboard,
    get_admin_professors_subpanel_keyboard,
    get_admin_users_subpanel_keyboard,
    get_pending_verification_keyboard,
    get_locker_capacity_keyboard,
    get_lottery_admin_keyboard,
    get_lottery_preview_keyboard,
    get_applicant_management_keyboard,
    get_admin_settlement_actions_keyboard,
    get_admin_receipt_approval_keyboard,
    get_back_to_lockers_keyboard,
    get_book_management_keyboard,
    get_pamphlet_management_keyboard,
    get_user_management_keyboard,
    get_pagination_keyboard,
    get_cancel_reply_keyboard,
    get_main_menu_keyboard
)
from services.lottery import (
    generate_lottery_preview,
    confirm_and_apply_lottery,
    promote_first_reserve_candidate,
    get_lottery_capacity_report,
    get_available_lottery_lockers_conditions
)
from services.export import export_lockers_to_excel
from handlers.lockers import sync_user_with_preexisting_lockers
from config import settings

router = Router()

class AdminLockerStates(StatesGroup):
    waiting_for_previous_owner = State()
    waiting_for_search_number = State()
    waiting_for_lottery_years = State()
    waiting_for_location = State()
    waiting_for_settlement_time = State()

class EditLockerOwnerStates(StatesGroup):
    waiting_owner1_name = State()
    waiting_owner1_std_id = State()
    waiting_owner2_name = State()
    waiting_owner2_std_id = State()

class AdminStates(StatesGroup):
    # Settlement & Broadcast
    waiting_for_student_search = State()
    waiting_for_broadcast_text = State()
    waiting_for_manual_locker_student = State()
    waiting_for_manual_locker_num = State()

    # Manual Locker Creation
    waiting_for_new_locker_number = State()
    waiting_for_new_locker_capacity = State()

    # Book Addition
    waiting_for_book_title = State()
    waiting_for_book_author = State()
    waiting_for_book_category = State()
    waiting_for_book_course = State()
    waiting_for_book_quantity = State()
    waiting_for_book_edition = State()

    # Digital Book Upload
    waiting_for_digital_book_search = State()
    waiting_for_digital_book_file = State()

    # Library Management
    waiting_for_book_edit_meta = State()
    waiting_for_book_edit_qty = State()
    waiting_for_lib_schedule_text = State()

    # User Management
    waiting_for_user_search = State()
    waiting_for_user_edit_name = State()
    waiting_for_user_edit_sid = State()

    # Pamphlets Management
    waiting_for_pamphlet_edit = State()
    waiting_for_pamphlet_replace_file = State()
    waiting_for_pamphlet_prof = State()
    waiting_for_pamphlet_course = State()
    waiting_for_pamphlet_title = State()
    waiting_for_pamphlet_doc = State()

def is_admin_user(user_id: int) -> bool:
    return settings.is_any_admin(user_id)

# Handover schedule configuration (saved in memory, defaults to council standard)
CURRENT_HANDOVER_SCHEDULE = "شنبه‌ها و سه‌شنبه‌ها ساعت ۱۲ الی ۱۳ در دفتر شورای صنفی"

# =========================================================================
# 1. Main Admin Menu & Sub-Panel Routing
# =========================================================================

@router.message(F.text == "👑 پنل مدیریت شورا")
async def open_admin_panel(message: Message, state: FSMContext):
    """منوی پیشخوان اصلی مدیریت شورا با ۶ بخش تفکیک‌شده"""
    if not is_admin_user(message.from_user.id):
        await message.answer("⚠️ این بخش صرفاً مخصوص اعضای مجاز شورای صنفی می‌باشد.")
        return

    await state.clear()
    text = (
        "👑 **پیشخوان مدیریت شورای صنفی دانشکده مهندسی پزشکی**\n\n"
        "لطفاً بخش مدیریتی مورد نظر خود را انتخاب فرمایید:"
    )
    await message.answer(text, reply_markup=get_admin_main_keyboard(message.from_user.id), parse_mode="Markdown")

@router.callback_query(F.data == "admin_back_to_panel")
async def cb_admin_back(callback: CallbackQuery, state: FSMContext):
    """بازگشت به پیشخوان اصلی مدیریت شورا"""
    await state.clear()
    text = (
        "👑 **پیشخوان مدیریت شورای صنفی دانشکده مهندسی پزشکی**\n\n"
        "لطفاً بخش مدیریتی مورد نظر خود را انتخاب فرمایید:"
    )
    kb = get_admin_main_keyboard(callback.from_user.id)
    try:
        if callback.message.photo:
            await callback.message.delete()
            await callback.message.answer(text, reply_markup=kb, parse_mode="Markdown")
        else:
            await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data == "admin_close")
async def cb_admin_close(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.delete()
    await callback.answer("پنل مدیریت بسته شد.")

# =========================================================================
# Sub-Panel 1: Library (📚 پنل مدیریت کتابخانه)
# =========================================================================

@router.callback_query(F.data == "admin_subpanel_library")
async def cb_admin_subpanel_library(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    if settings.is_locker_admin(callback.from_user.id):
        await callback.answer("⛔ شما تنها به بخشهای احراز هویت و کمدها دسترسی دارید.", show_alert=True)
        return
    await state.clear()
    async with async_session_factory() as session:
        is_enabled = await is_global_borrowing_enabled(session)
    text = (
        "📚 **پنل اختصاصی مدیریت کتابخانه و امانات**\n\n"
        "از این بخش می‌توانید کتاب‌های مخزن را مشاهده و ویرایش کرده، کتب جدید ثبت کنید، "
        "نسخه دیجیتال الصاق نمایید و زمان‌بندی تحویل حضوری را تنظیم فرمایید:"
    )
    kb = get_admin_library_subpanel_keyboard(is_enabled=is_enabled)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
    except Exception:
        await callback.message.answer(text, reply_markup=kb, parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data.startswith("admin_lib_list_books:"))
async def cb_admin_lib_list_books(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    page = int(callback.data.split(":")[1])
    per_page = 6

    async with async_session_factory() as session:
        b_stmt = select(Book).order_by(Book.id.desc())
        b_res = await session.execute(b_stmt)
        all_books = b_res.scalars().all()

        # Query active loan counts
        l_stmt = (
            select(BookLoan.book_id, BookLoan.status, func.count(BookLoan.id))
            .where(BookLoan.status.in_(["borrowed", "frozen"]))
            .group_by(BookLoan.book_id, BookLoan.status)
        )
        l_res = await session.execute(l_stmt)
        loan_counts = {}
        for book_id, status_val, count_val in l_res.all():
            if book_id not in loan_counts:
                loan_counts[book_id] = {"borrowed": 0, "frozen": 0}
            loan_counts[book_id][status_val] = count_val

    if not all_books:
        await callback.answer("هیچ کتابی در سامانه ثبت نشده است.", show_alert=True)
        return

    total_pages = max(1, math.ceil(len(all_books) / per_page))
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    page_books = all_books[start_idx:start_idx + per_page]

    buttons = []
    for b in page_books:
        b_counts = loan_counts.get(b.id, {"borrowed": 0, "frozen": 0})
        avail = b.available_quantity
        borr = b_counts.get("borrowed", 0)
        froz = b_counts.get("frozen", 0)
        indicator = f"[🟢:{avail} | 🟡:{borr} | 🔒:{froz}]"
        buttons.append([
            InlineKeyboardButton(
                text=f"📖 {b.title[:20]} {indicator}",
                callback_data=f"admin_book_card:{b.id}"
            )
        ])

    # Nav buttons
    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="◀️ صفحه قبل", callback_data=f"admin_lib_list_books:{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"📄 {page} از {total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="صفحه بعد ▶️", callback_data=f"admin_lib_list_books:{page + 1}"))
    buttons.append(nav_row)
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کتابخانه", callback_data="admin_subpanel_library")])

    text = (
        "📋 **فهرست و وضعیت تفصیلی تمام کتاب‌های مخزن:**\n\n"
        "راهنمای نشانگرها:\n"
        "🟢 موجود در قفسه | 🟡 در دست امانت | 🔒 فریز ۷۲ ساعته\n\n"
        "جهت مشاهده، ویرایش، حذف یا الصاق فایل روی هر کتاب کلیک نمایید:"
    )
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data.startswith("admin_book_card:"))
async def cb_admin_book_card(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        b_stmt = select(Book).where(Book.id == book_id)
        b_res = await session.execute(b_stmt)
        book = b_res.scalars().first()

        if not book:
            await callback.answer("کتاب یافت نشد!", show_alert=True)
            return

        # Loan counts
        l_stmt = (
            select(BookLoan.status, func.count(BookLoan.id))
            .where(BookLoan.book_id == book_id, BookLoan.status.in_(["borrowed", "frozen"]))
            .group_by(BookLoan.status)
        )
        l_res = await session.execute(l_stmt)
        counts = {s: c for s, c in l_res.all()}

    borrowed_c = counts.get("borrowed", 0)
    frozen_c = counts.get("frozen", 0)

    text = (
        f"📚 **مدیریت اختصاصی کتاب «{book.title}»**\n\n"
        f"▫️ **عنوان:** {book.title}\n"
        f"▫️ **نویسنده/مترجم:** {book.author}\n"
        f"▫️ **ویرایش:** {book.edition} | **جلد:** {book.volume}\n"
        f"▫️ **درس مربوطه:** {book.course_name}\n"
        f"▫️ **تعداد کل نسخه:** {book.total_quantity} جلد\n"
        f"▫️ **موجودی فیزیکی در قفسه:** 🟢 {book.available_quantity} جلد\n"
        f"▫️ **در دست امانت فعال:** 🟡 {borrowed_c} جلد\n"
        f"▫️ **رزرو و فریز ۷۲ ساعته:** 🔒 {frozen_c} جلد\n"
        f"▫️ **امکان امانت فیزیکی:** {'مجاز ✅' if book.is_borrowable else 'مسدود ⛔'}\n"
        f"▫️ **نسخه دیجیتال (PDF):** {'✅ الصاق شده است' if book.has_digital else '❌ موجود نیست'}\n"
    )
    if book.is_donated and book.donated_by:
        text += f"▫️ **اهدایی از طرف:** {book.donated_by}\n"

    try:
        await callback.message.edit_text(
            text,
            reply_markup=get_book_management_keyboard(book.id, book.has_digital, book.is_borrowable),
            parse_mode="Markdown"
        )
    except Exception:
        pass
    try:
        await callback.answer()
    except Exception:
        pass

@router.callback_query(F.data.startswith("admin_book_edit_meta:"))
async def cb_admin_book_edit_meta(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])
    await state.update_data(edit_book_id=book_id)
    await state.set_state(AdminStates.waiting_for_book_edit_meta)
    await callback.message.answer(
        "✏️ **ویرایش عنوان و نویسنده کتاب:**\n\n"
        "لطفاً عنوان جدید و نام نویسنده را با خط تیره وارد فرمایید:\n"
        "*(مثال: اصول توانبخشی پزشکی - دکتر علیرضا نعمتی)*",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_book_edit_meta, F.text)
async def process_book_edit_meta(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    book_id = data.get("edit_book_id")

    if "-" not in text:
        await message.answer("⚠️ لطفاً عنوان و نویسنده را با علامت خط تیره (-) از هم جدا نمایید (یا «🔙 بازگشت» را لمس کنید):")
        return

    parts = [p.strip() for p in text.split("-", 1)]
    new_title, new_author = parts[0], parts[1]

    async with async_session_factory() as session:
        stmt = select(Book).where(Book.id == book_id)
        res = await session.execute(stmt)
        book = res.scalars().first()
        if book:
            book.title = new_title
            book.author = new_author
            await session.commit()

    await state.clear()
    await message.answer(
        f"✅ مشخصات کتاب با موفقیت به روز شد:\n📖 عنوان: {new_title}\n✍️ نویسنده: {new_author}",
        reply_markup=get_main_menu_keyboard(is_admin=True)
    )

@router.callback_query(F.data.startswith("admin_book_edit_qty:"))
async def cb_admin_book_edit_qty(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])
    await state.update_data(edit_book_id=book_id)
    await state.set_state(AdminStates.waiting_for_book_edit_qty)
    await callback.message.answer(
        "📦 **ویرایش موجودی فیزیکی کتاب:**\n\n"
        "لطفاً تعداد کل نسخه‌های موجود در مخزن را به صورت عدد وارد فرمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_book_edit_qty, F.text)
async def process_book_edit_qty(message: Message, state: FSMContext):
    text = message.text.strip()
    fa_digits = "۰۱۲۳۴۵۶۷۸۹"
    en_digits = "0123456789"
    qty_str = text.translate(str.maketrans(fa_digits, en_digits)).replace(" ", "")

    if not qty_str.isdigit():
        await message.answer("⚠️ لطفاً تعداد را به صورت عدد وارد فرمایید:")
        return

    new_qty = int(qty_str)
    data = await state.get_data()
    book_id = data.get("edit_book_id")

    async with async_session_factory() as session:
        stmt = select(Book).where(Book.id == book_id)
        res = await session.execute(stmt)
        book = res.scalars().first()
        if book:
            book.total_quantity = new_qty
            book.available_quantity = new_qty
            await session.commit()

    await state.clear()
    await message.answer(
        f"✅ تعداد موجودی کتاب با موفقیت به {new_qty} جلد تغییر یافت.",
        reply_markup=get_main_menu_keyboard(is_admin=True)
    )

@router.callback_query(F.data.startswith("admin_book_remove_pdf:"))
async def cb_admin_book_remove_pdf(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(Book).where(Book.id == book_id)
        res = await session.execute(stmt)
        book = res.scalars().first()
        if book:
            book.has_digital = False
            book.digital_file_id = None
            book.digital_message_id = None
            await session.commit()

    await callback.answer("فایل PDF با موفقیت از کتاب حذف شد.")
    # Refresh card
    await cb_admin_book_card(callback)

@router.callback_query(F.data.startswith("admin_book_attach_pdf:"))
async def cb_admin_book_attach_pdf(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])
    await state.update_data(digital_book_id=book_id)
    await state.set_state(AdminStates.waiting_for_digital_book_file)
    await callback.message.answer(
        "📄 **الصاق نسخه دیجیتال کتاب:**\n\n"
        "لطفاً فایل PDF دیجیتال کتاب را به صورت Document ارسال فرمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("admin_book_delete_confirm:"))
async def cb_admin_book_del_confirm(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🗑️ بله، کتاب به طور کامل حذف شود", callback_data=f"admin_book_del_exec:{book_id}"),
                InlineKeyboardButton(text="🔙 انصراف", callback_data=f"admin_book_card:{book_id}")
            ]
        ]
    )
    await callback.message.edit_text(
        "⚠️ **هشدار حذف کتاب از سیستم:**\n\n"
        "آیا از حذف کامل این کتاب از مخزن شورا اطمینان دارید؟ کلیه امانات گذشته نیز پاک خواهد شد.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("admin_book_del_exec:"))
async def cb_admin_book_del_exec(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(Book).where(Book.id == book_id)
        res = await session.execute(stmt)
        book = res.scalars().first()
        if book:
            await session.delete(book)
            await session.commit()

    await callback.answer("کتاب با موفقیت حذف گردید.", show_alert=True)
    # Redirect to books list
    callback.data = "admin_lib_list_books:1"
    await cb_admin_lib_list_books(callback)

# Toggle global borrowing status
@router.callback_query((F.data == "toggle_global_borrowing") | (F.data == "admin_lib_toggle_borrowing"))
async def cb_toggle_global_borrowing(callback: CallbackQuery):
    if settings.is_locker_admin(callback.from_user.id):
        await callback.answer("⛔ شما تنها به بخشهای احراز هویت و کمدها دسترسی دارید.", show_alert=True)
        return
    await callback.answer()
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        current_status = await is_global_borrowing_enabled(session)
        new_status = not current_status
        await set_global_borrowing_enabled(session, new_status)
        await session.commit()

    text = (
        "📚 **پنل اختصاصی مدیریت کتابخانه و امانات**\n\n"
        "از این بخش می‌توانید کتاب‌های مخزن را مشاهده و ویرایش کرده، کتب جدید ثبت کنید، "
        "نسخه دیجیتال الصاق نمایید و زمان‌بندی تحویل حضوری را تنظیم فرمایید:"
    )
    kb = get_admin_library_subpanel_keyboard(is_enabled=new_status)
    try:
        await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
    except Exception:
        pass

# Toggle per-book borrowing status
@router.callback_query(F.data.startswith("toggle_book_borrow:"))
async def cb_toggle_book_borrow(callback: CallbackQuery):
    if settings.is_locker_admin(callback.from_user.id):
        await callback.answer("⛔ شما تنها به بخشهای احراز هویت و کمدها دسترسی دارید.", show_alert=True)
        return
    await callback.answer()
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        b_stmt = select(Book).where(Book.id == book_id)
        b_res = await session.execute(b_stmt)
        book = b_res.scalars().first()
        if not book:
            return

        book.is_borrowable = not book.is_borrowable
        if not book.is_borrowable:
            # When closing physical borrowing, handle pending physical loan requests
            pending_stmt = select(BookLoan).where(
                BookLoan.book_id == book.id,
                BookLoan.status == "requested"
            )
            pending_res = await session.execute(pending_stmt)
            for p_loan in pending_res.scalars().all():
                p_loan.status = "cancelled"
                book.available_quantity += 1

        await session.commit()

    callback.data = f"admin_book_card:{book_id}"
    await cb_admin_book_card(callback)

# Handover schedule settings
@router.callback_query(F.data == "admin_lib_schedule_setting")
async def cb_admin_lib_schedule_setting(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    global CURRENT_HANDOVER_SCHEDULE

    async with async_session_factory() as session:
        f_count = (await session.execute(select(func.count(BookLoan.id)).where(BookLoan.status == "frozen"))).scalar() or 0

    text = (
        "⏰ **برنامه زمان‌بندی تحویل حضوری کتب فیزیکی:**\n\n"
        f"📅 **برنامه فعلی:**\n`{CURRENT_HANDOVER_SCHEDULE}`\n\n"
        f"🔒 **تعداد کتب در انتظار تحویل حضوری (فریز شده):** {f_count} جلد\n\n"
        "از گزینه‌های زیر می‌توانید برنامه تحویل را تغییر داده یا به دانشجویان دارای رزرو فعال اعلان بفرستید:"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 ارسال اعلان زمان‌بندی به رزروهای فعال", callback_data="admin_lib_notify_frozen")],
            [InlineKeyboardButton(text="✏️ ویرایش متن زمان‌بندی تحویل", callback_data="admin_lib_edit_schedule")],
            [InlineKeyboardButton(text="🔙 بازگشت به پنل کتابخانه", callback_data="admin_subpanel_library")]
        ]
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data == "admin_lib_edit_schedule")
async def cb_admin_lib_edit_schedule(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_lib_schedule_text)
    await callback.message.answer(
        "✏️ لطفاً متن جدید برنامه مراجعه و تحویل کتب را ارسال فرمایید:\n"
        "*(مثال: روزهای فرد ساعت ۱۰ تا ۱۲ در دفتر شورا)*",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_lib_schedule_text, F.text)
async def process_lib_schedule_text(message: Message, state: FSMContext):
    global CURRENT_HANDOVER_SCHEDULE
    CURRENT_HANDOVER_SCHEDULE = message.text.strip()
    await state.clear()
    await message.answer(
        f"✅ برنامه تحویل حضوری کتب با موفقیت تغییر یافت:\n`{CURRENT_HANDOVER_SCHEDULE}`",
        reply_markup=get_main_menu_keyboard(is_admin=True),
        parse_mode="Markdown"
    )

@router.callback_query(F.data == "admin_lib_notify_frozen")
async def cb_admin_lib_notify_frozen(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return
    global CURRENT_HANDOVER_SCHEDULE

    async with async_session_factory() as session:
        stmt = (
            select(BookLoan, Book, User)
            .join(Book, BookLoan.book_id == Book.id)
            .join(User, BookLoan.user_id == User.id)
            .where(BookLoan.status == "frozen")
        )
        res = await session.execute(stmt)
        records = res.all()

    if not records:
        await callback.answer("هیچ رزرو فریز شده‌ای در سیستم وجود ندارد.", show_alert=True)
        return

    sent_count = 0
    for loan, book, user in records:
        msg = (
            "🔔 **اطلاعیه زمان‌بندی تحویل حضوری کتاب فیزیکی**\n\n"
            f"دانشجوی گرامی {user.full_name or ''}،\n"
            f"کتاب «**{book.title}**» برای شما در وضعیت فریز قرار دارد.\n\n"
            f"🕒 **ساعات مراجعه به دفتر شورا جهت تحویل:**\n{CURRENT_HANDOVER_SCHEDULE}\n\n"
            "لطفاً در مهلت مقرر با همراه داشتن کارت دانشجویی مراجعه فرمایید. 🌸"
        )
        try:
            await bot.send_message(chat_id=user.id, text=msg, parse_mode="Markdown")
            sent_count += 1
        except Exception:
            pass

    await callback.answer(f"اعلان با موفقیت برای {sent_count} دانشجو ارسال شد.", show_alert=True)

# =========================================================================
# Sub-Panel 2: Lockers (🚪 پنل مدیریت کمدها)
# =========================================================================

@router.callback_query((F.data == "admin_subpanel_lockers") | (F.data == "admin_lockers"))
async def cb_admin_subpanel_lockers(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.clear()
    text = (
        "🚪 **پنل اختصاصی امور کمدهای دانشجویی**\n\n"
        "از این بخش می‌توانید کمدهای جدید ثبت کنید، آمار ظرفیت را ببینید، "
        "ثبت‌نام و قرعه‌کشی را مدیریت نمایید، کمد دستی تخصیص دهید و خروجی اکسل دریافت کنید:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_admin_lockers_subpanel_keyboard(), parse_mode="Markdown")
    except Exception:
        await callback.message.answer(text, reply_markup=get_admin_lockers_subpanel_keyboard(), parse_mode="Markdown")
    await callback.answer()

# Feature 1: Search Locker by Number (جستجوی شماره کمد در پنل ادمین)
@router.callback_query(F.data == "admin_lockers_search")
async def cb_admin_lockers_search(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminLockerStates.waiting_for_search_number)
    await callback.message.answer(
        "لطفاً شماره کمد مورد نظر را ارسال کنید (مثلاً ۱۰۵):",
        reply_markup=get_cancel_reply_keyboard()
    )
    await callback.answer()

@router.message(AdminLockerStates.waiting_for_search_number, F.text)
async def process_search_locker_number(message: Message, state: FSMContext):
    if not is_admin_user(message.from_user.id):
        await state.clear()
        return

    text = message.text.strip()
    if text == "❌ انصراف و بازگشت":
        await state.clear()
        await message.answer("جستجو لغو شد.", reply_markup=get_main_menu_keyboard(is_admin=True))
        return

    fa_digits = "۰۱۲۳۴۵۶۷۸۹"
    en_digits = "0123456789"
    search_num = text.translate(str.maketrans(fa_digits, en_digits)).strip()

    async with async_session_factory() as session:
        stmt = (
            select(Locker)
            .where(Locker.locker_number == search_num)
        )
        res = await session.execute(stmt)
        locker = res.scalars().first()

    await state.clear()

    if locker:
        await send_or_edit_locker_card(message, locker.id, is_edit=False)
    else:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت به منوی کمدها", callback_data="admin_subpanel_lockers")]]
        )
        await message.answer("❌ کمدی با این شماره در سیستم یافت نشد.", reply_markup=kb)

# Feature 2: Manual Locker Creation
@router.callback_query(F.data == "admin_add_locker")
async def cb_admin_add_locker(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_new_locker_number)
    await callback.message.answer(
        "➕ **افزودن کمد جدید به سامانه**\n\n"
        "لطفاً **شماره کمد جدید** را وارد نمایید (مثال: 131):",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_new_locker_number, F.text)
async def process_new_locker_number(message: Message, state: FSMContext):
    text = message.text.strip()
    fa_digits = "۰۱۲۳۴۵۶۷۸۹"
    en_digits = "0123456789"
    num_clean = text.translate(str.maketrans(fa_digits, en_digits)).replace(" ", "")

    if not num_clean.isdigit():
        await message.answer("⚠️ لطفاً شماره کمد را به صورت عددی وارد نمایید (یا «🔙 بازگشت» را لمس فرمایید):")
        return

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.locker_number == num_clean)
        res = await session.execute(stmt)
        existing = res.scalars().first()
        if existing:
            await message.answer(f"⚠️ کمد شماره «{num_clean}» قبلاً در سامانه ثبت شده است! لطفاً شماره دیگری وارد فرمایید:")
            return

    await state.update_data(new_locker_number=num_clean)
    await state.set_state(AdminStates.waiting_for_new_locker_capacity)
    await message.answer(
        f"🔢 شماره کمد: **{num_clean}**\n\n"
        "اکنون لطفاً **ظرفیت و نوع کمد** را انتخاب فرمایید:",
        reply_markup=get_locker_capacity_keyboard(),
        parse_mode="Markdown"
    )

@router.callback_query(AdminStates.waiting_for_new_locker_capacity, F.data.startswith("admin_locker_cap:"))
async def cb_process_new_locker_capacity(callback: CallbackQuery, state: FSMContext):
    capacity = callback.data.split(":")[1]
    data = await state.get_data()
    locker_number = data.get("new_locker_number")

    if not locker_number:
        await state.clear()
        await callback.message.answer("خطا در بازیابی شماره کمد. لطفاً مجدداً اقدام فرمایید.", reply_markup=get_admin_lockers_subpanel_keyboard())
        return

    async with async_session_factory() as session:
        new_locker = Locker(
            locker_number=locker_number,
            location="دانشکده مهندسی پزشکی",
            status="available",
            capacity=capacity,
            key_settled=True
        )
        session.add(new_locker)
        await session.commit()

    await state.clear()
    await callback.message.answer(
        "✅ **کمد جدید با موفقیت به سامانه افزوده شد:**\n\n"
        f"▫️ **شماره کمد:** `{locker_number}`\n"
        f"▫️ **نوع ظرفیت:** {capacity}\n"
        "▫️ **وضعیت فعلی:** آزاد و آماده واگذاری",
        reply_markup=get_main_menu_keyboard(is_admin=True),
        parse_mode="Markdown"
    )
    await callback.answer("کمد با موفقیت ثبت شد.")

# Feature 3: Detailed Locker Stats
@router.callback_query(F.data == "admin_lockers_detailed_stats")
async def cb_admin_lockers_detailed_stats(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        total = (await session.execute(select(func.count(Locker.id)))).scalar() or 0
        allocated = (await session.execute(select(func.count(Locker.id)).where(Locker.status == "allocated"))).scalar() or 0
        pending_applicants_count = (await session.execute(select(func.count(LockerApplication.id)).where(LockerApplication.status.in_(["applied", "pending"])))).scalar() or 0
        winners_count = (await session.execute(select(func.count(LockerApplication.id)).where(LockerApplication.status.in_(["winner", "winner_pending_payment", "payment_pending", "payment_submitted"])))).scalar() or 0
        reserves_count = (await session.execute(select(func.count(LockerApplication.id)).where(LockerApplication.status == "reserve"))).scalar() or 0
        stmt_avail = select(Locker).where(Locker.status == "available").order_by(Locker.locker_number.asc())
        res_avail = await session.execute(stmt_avail)
        available_lockers = res_avail.scalars().all()

    avail_count = len(available_lockers)
    avail_numbers = [l.locker_number for l in available_lockers]

    if avail_numbers:
        num_chunks = [", ".join(avail_numbers[i:i+8]) for i in range(0, len(avail_numbers), 8)]
        formatted_nums = "\n".join(num_chunks)
    else:
        formatted_nums = "هیچ کمد خالی در سامانه موجود نیست."

    msg_text = (
        "📊 **آمار و وضعیت دقیق کمدهای دانشجویی:**\n\n"
        f"▫️ **تعداد کل کمدهای سامانه:** {total} کمد\n"
        f"▫️ **کمدهای تخصیص‌یافته (اشغال):** {allocated} کمد\n"
        f"▫️ **کمدهای خالی و باقیمانده:** **{avail_count} کمد**\n\n"
        f"👥 **متقاضیان در انتظار قرعه‌کشی:** {pending_applicants_count} نفر\n"
        f"🏆 **برندگان در انتظار تکمیل پرداخت:** {winners_count} نفر\n"
        f"⏳ **اعضای لیست ذخیره:** {reserves_count} نفر\n\n"
        "📋 **فهرست شماره کمدهای خالی و آماده واگذاری:**\n"
        f"`{formatted_nums}`"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")]]
    )
    await callback.message.edit_text(msg_text, reply_markup=kb, parse_mode="Markdown")
    await callback.answer()

# Feature 4: Toggle Registration
@router.callback_query(F.data == "admin_toggle_locker_reg")
async def cb_admin_toggle_locker_reg(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        stmt = select(LockerLotteryPeriod).order_by(LockerLotteryPeriod.id.desc())
        res = await session.execute(stmt)
        period = res.scalars().first()

        if not period:
            period = LockerLotteryPeriod(
                title="دوره ثبت‌نام کمد نیمسال جاری",
                is_open=True
            )
            session.add(period)
            await session.commit()
            new_status = True
        else:
            period.is_open = not period.is_open
            new_status = period.is_open
            await session.commit()

    if new_status:
        alert_msg = "🔓 ثبت‌نام کمدها با موفقیت فعال شد. دانشجویان هم‌اکنون می‌توانند در قرعه‌کشی ثبت‌نام نمایند."
    else:
        alert_msg = "🔒 ثبت‌نام کمدها با موفقیت بسته شد. متقاضیان جدید امکان ثبت‌نام نخواهند داشت."

    await callback.answer(alert_msg, show_alert=True)
    await cb_admin_subpanel_lockers(callback, FSMContext)

# Lottery Menu & Execution
@router.callback_query(F.data.in_(["admin_lottery_menu", "cb_admin_lottery", "admin_lottery"]))
async def cb_admin_lottery_menu(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        report = await get_lottery_capacity_report(session)
        is_open = report.get("is_open", False)

    text = (
        "🎲 **مدیریت قرعه‌کشی کمدهای دانشجویی**\n\n"
        f"وضعیت ثبت‌نام فعلی: **{'🔓 باز' if is_open else '🔒 بسته'}**\n\n"
        "📊 **گزارش زنده ظرفیت و متقاضیان قرعه‌کشی:**\n\n"
        f"👥 **متقاضیان دونفره:** {report['pending_pair_apps']} گروه\n"
        f"🚪 **کمدهای ۲ نفره خالی:** {report['avail_pair_lockers']} عدد\n"
        f"⚖️ **وضعیت:** {report['pair_status']}\n"
        "-----------------------------\n"
        f"👤 **متقاضیان تک‌نفره:** {report['pending_single_apps']} نفر\n"
        f"🚪 **کمدهای ۱ نفره خالی:** {report['avail_single_lockers']} عدد\n"
        f"⚖️ **وضعیت:** {report['single_status']}\n\n"
        "اقدام مورد نظر را انتخاب فرمایید:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_lottery_admin_keyboard(is_open), parse_mode="Markdown")
    except Exception:
        await callback.message.answer(text, reply_markup=get_lottery_admin_keyboard(is_open), parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data == "admin_lottery_refresh_report")
async def cb_admin_lottery_refresh_report(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        report = await get_lottery_capacity_report(session)
        is_open = report.get("is_open", False)

    text = (
        "🎲 **مدیریت قرعه‌کشی کمدهای دانشجویی**\n\n"
        f"وضعیت ثبت‌نام فعلی: **{'🔓 باز' if is_open else '🔒 بسته'}**\n\n"
        "📊 **گزارش زنده ظرفیت و متقاضیان قرعه‌کشی:**\n\n"
        f"👥 **متقاضیان دونفره:** {report['pending_pair_apps']} گروه\n"
        f"🚪 **کمدهای ۲ نفره خالی:** {report['avail_pair_lockers']} عدد\n"
        f"⚖️ **وضعیت:** {report['pair_status']}\n"
        "-----------------------------\n"
        f"👤 **متقاضیان تک‌نفره:** {report['pending_single_apps']} نفر\n"
        f"🚪 **کمدهای ۱ نفره خالی:** {report['avail_single_lockers']} عدد\n"
        f"⚖️ **وضعیت:** {report['single_status']}\n\n"
        "اقدام مورد نظر را انتخاب فرمایید:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_lottery_admin_keyboard(is_open), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("🔄 گزارش ظرفیت با موفقیت به‌روزرسانی شد.", show_alert=False)

@router.callback_query(F.data == "admin_lottery_toggle")
async def cb_lottery_toggle(callback: CallbackQuery):
    await cb_admin_toggle_locker_reg(callback)

@router.callback_query(F.data == "admin_lottery_run")
async def cb_lottery_run(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await callback.answer("در حال محاسبه نتایج پیشنهادی قرعه‌کشی...")
    preview = await generate_lottery_preview()
    if not preview.get("success"):
        await callback.message.answer(f"❌ {preview.get('message', 'خطا در اجرای قرعه‌کشی')}")
        return

    pair_winners = preview.get("pair_winners", [])
    single_winners = preview.get("single_winners", [])
    pair_reserves = preview.get("pair_reserves", [])
    single_reserves = preview.get("single_reserves", [])
    capacity_to_draw = preview.get("capacity_to_draw", 0)
    avail_pair_lockers = preview.get("avail_pair_lockers", 0)
    avail_single_lockers = preview.get("avail_single_lockers", 0)
    total_pair_apps = preview.get("total_pair_apps", 0)
    total_single_apps = preview.get("total_single_apps", 0)
    available_lockers = preview.get("available_lockers", 0)

    winner_locker_numbers = preview.get("winner_locker_numbers", {})

    lines = [
        "📊 <b>پیش‌نمایش تفکیک‌شده قرعه‌کشی کمدها:</b>\n",
        f"👥 <b>کمدهای دونفره (ظرفیت ۲):</b>",
        f"▫️ متقاضیان: {total_pair_apps} گروه | کمدهای خالی: {avail_pair_lockers} عدد",
        f"▫️ تخصیص: {len(pair_winners)} کمد",
    ]

    if pair_winners:
        lines.append("\n🏆 <b>برندگان دونفره:</b>")
        for idx, w in enumerate(pair_winners, start=1):
            u1 = w.user
            u2 = w.partner_user
            u1_name = u1.full_name if u1 else "نامشخص"
            u1_sid = u1.student_id if u1 else "-"
            u2_name = u2.full_name if u2 else (w.partner_full_name or (f"ش.د {w.partner_student_id}" if w.partner_student_id else "هم‌گروهی"))
            lk_num = winner_locker_numbers.get(w.id, "-")
            lines.append(f"{idx}. {html.escape(u1_name)} و {html.escape(u2_name)} - ش.د: <code>{u1_sid}</code> (کمد شماره {lk_num})")
    else:
        lines.append("<i>هیچ متقاضی یا کمد دونفره‌ای تخصیص داده نشد.</i>")

    if pair_reserves:
        lines.append("\n⏳ <b>لیست ذخیره دونفره:</b>")
        for idx, r in enumerate(pair_reserves, start=1):
            u1 = r.user
            u1_name = u1.full_name if u1 else "نامشخص"
            lines.append(f"{idx}. {html.escape(u1_name)} (اولویت {idx})")

    lines.append("\n-----------------------------\n")
    lines.append(f"👤 <b>کمدهای تک‌نفره (ظرفیت ۱):</b>")
    lines.append(f"▫️ متقاضیان: {total_single_apps} نفر | کمدهای خالی: {avail_single_lockers} عدد")
    lines.append(f"▫️ تخصیص: {len(single_winners)} کمد")

    if single_winners:
        lines.append("\n🏆 <b>برندگان تک‌نفره:</b>")
        for idx, w in enumerate(single_winners, start=1):
            u1 = w.user
            u1_name = u1.full_name if u1 else "نامشخص"
            u1_sid = u1.student_id if u1 else "-"
            lk_num = winner_locker_numbers.get(w.id, "-")
            lines.append(f"{idx}. {html.escape(u1_name)} - ش.د: <code>{u1_sid}</code> (کمد شماره {lk_num})")
    else:
        lines.append("<i>هیچ متقاضی یا کمد تک‌نفره‌ای تخصیص داده نشد.</i>")

    if single_reserves:
        lines.append("\n⏳ <b>لیست ذخیره تک‌نفره:</b>")
        for idx, r in enumerate(single_reserves, start=1):
            u1 = r.user
            u1_name = u1.full_name if u1 else "نامشخص"
            lines.append(f"{idx}. {html.escape(u1_name)} (اولویت {idx})")

    lines.append(f"\n📌 <b>مجموع کل کمدهای تخصیص‌یافته:</b> {capacity_to_draw} عدد از {available_lockers} کمد خالی")

    summary_card = "\n".join(lines)

    await state.update_data(
        lottery_winner_ids=preview.get("winner_ids", []),
        lottery_reserve_ids=preview.get("reserve_ids", []),
        lottery_period_id=preview.get("period_id"),
        lottery_winner_locker_map=preview.get("winner_locker_map", {})
    )

    await callback.message.answer(
        summary_card,
        reply_markup=get_lottery_preview_keyboard(),
        parse_mode="HTML"
    )

@router.callback_query(F.data == "confirm_lottery_results")
async def cb_confirm_lottery_results(callback: CallbackQuery, state: FSMContext, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return
    data = await state.get_data()
    winner_ids = data.get("lottery_winner_ids")
    reserve_ids = data.get("lottery_reserve_ids")
    period_id = data.get("lottery_period_id")
    winner_locker_map = data.get("lottery_winner_locker_map")

    if not winner_ids and not reserve_ids:
        await callback.answer("اطلاعات پیش‌نمایش یافت نشد یا منقضی شده است.", show_alert=True)
        return

    await callback.answer("در حال ثبت نتایج و ارسال پیام‌ها به برندگان...")
    res = await confirm_and_apply_lottery(bot, winner_ids, reserve_ids, period_id, winner_locker_map=winner_locker_map)
    await state.clear()

    lost_count = res.get('lost_count', 0)
    result_text = (
        "✅ <b>نتایج قرعه‌کشی با موفقیت نهایی و ثبت شد.</b>\n\n"
        f"▫️ برندگان تأیید شده: {res.get('winners_count', 0)} نفر\n"
        f"▫️ اعضای لیست ذخیره: {res.get('reserves_count', 0)} نفر\n"
        f"▫️ متقاضیان برنده نشده (وضعیت LOST): {lost_count} نفر\n"
        f"▫️ پیام‌های ارسالی به برندگان: {res.get('notified_count', 0)} پیام\n\n"
        "وضعیت متقاضیان برنده به «در انتظار واریز هزینه» تغییر یافت."
    )
    await callback.message.edit_text(result_text, reply_markup=get_admin_lockers_subpanel_keyboard(), parse_mode="HTML")

@router.callback_query(F.data == "cancel_lottery_preview")
async def cb_cancel_lottery_preview(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.clear()
    await callback.message.edit_text(
        "❌ نتایج پیشنهادی قرعه‌کشی لغو شد و هیچ تغییری در سامانه اعمال نگردید.",
        reply_markup=get_admin_lockers_subpanel_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer("پیش‌نمایش لغو شد.")

@router.callback_query(F.data == "admin_lockers_lottery_config")
async def cb_admin_lockers_lottery_config(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        stmt = select(LockerLotteryPeriod).order_by(LockerLotteryPeriod.id.desc())
        period = (await session.execute(stmt)).scalars().first()

    years_str = period.allowed_entrance_years if (period and period.allowed_entrance_years) else "همه ورودی‌ها مجاز"
    target_count = period.target_locker_count if period else 50
    cost = period.cost if period else "۲۳۰,۰۰۰ تومان"

    text = (
        "⚙️ <b>تنظیمات دوره قرعه‌کشی کمدها</b>\n\n"
        f"▫️ <b>عنوان دوره:</b> {period.title if period else 'دوره جاری'}\n"
        f"▫️ <b>تعداد کمدهای هدف قرعه‌کشی:</b> {target_count} کمد\n"
        f"▫️ <b>ورودی‌های مجاز:</b> <code>{years_str}</code>\n"
        f"▫️ <b>مبلغ اجاره:</b> {cost}\n\n"
        "جهت تغییر ورودی‌های مجاز دکمه زیر را لمس فرمایید:"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ تنظیم ورودی‌های مجاز", callback_data="admin_lockers_edit_years")],
            [InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")]
        ]
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data == "admin_lockers_edit_years")
async def cb_admin_lockers_edit_years(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminLockerStates.waiting_for_lottery_years)
    await callback.message.answer(
        "لطفاً سال‌های ورودی مجاز را با کاما جدا کرده و ارسال فرمایید (مثلاً: <code>400,401,402,403</code>) یا برای مجاز بودن همه ورودی‌ها عبارت «همه» را ارسال کنید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

@router.message(AdminLockerStates.waiting_for_lottery_years, F.text)
async def process_lottery_years_save(message: Message, state: FSMContext):
    if not is_admin_user(message.from_user.id):
        await state.clear()
        return
    text = message.text.strip()
    if text == "❌ انصراف و بازگشت":
        await state.clear()
        await message.answer("تنظیمات لغو شد.", reply_markup=get_main_menu_keyboard(is_admin=True))
        return

    fa_digits = "۰۱۲۳۴۵۶۷۸۹"
    en_digits = "0123456789"
    cleaned = text.translate(str.maketrans(fa_digits, en_digits)).replace("،", ",")
    if cleaned in ["همه", "all", "*", "-"]:
        val_to_save = ""
    else:
        parts = [p.strip() for p in cleaned.split(",") if p.strip()]
        val_to_save = ",".join(parts)

    async with async_session_factory() as session:
        stmt = select(LockerLotteryPeriod).order_by(LockerLotteryPeriod.id.desc())
        period = (await session.execute(stmt)).scalars().first()
        if not period:
            period = LockerLotteryPeriod(title="دوره ثبت‌نام کمد نیمسال جاری", is_open=True)
            session.add(period)
        period.allowed_entrance_years = val_to_save
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ ورودی‌های مجاز با موفقیت به <code>{val_to_save or 'همه'}</code> به‌روزرسانی شد.",
        reply_markup=get_main_menu_keyboard(is_admin=True),
        parse_mode="HTML"
    )

@router.callback_query(F.data == "admin_lottery_notify_winners")
async def cb_lottery_notify(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        stmt = (
            select(LockerApplication, User)
            .join(User, LockerApplication.user_id_1 == User.id)
            .where(LockerApplication.status.in_(["winner", "winner_pending_payment"]))
        )
        res = await session.execute(stmt)
        winners = res.all()

    if not winners:
        await callback.answer("هیچ برنده‌ای در انتظار پرداخت یافت نشد.", show_alert=True)
        return

    notified = 0
    for app, user in winners:
        msg = (
            "🎉 **تبریک! شما در قرعه‌کشی کمد دانشجویی برنده شده‌اید.**\n\n"
            "لطفاً جهت نهایی‌سازی واگذاری کمد، مبلغ ۲۳۰,۰۰۰ تومان را واریز نموده و "
            "از بخش «🗄️ امور کمدها -> ارسال تصویر فیش واریز» فیش را ارسال فرمایید.\n"
            "⏳ مهلت واریز: حداکثر ۴۸ ساعت"
        )
        try:
            await bot.send_message(chat_id=user.id, text=msg, parse_mode="Markdown")
            notified += 1
        except Exception:
            pass

    await callback.answer(f"پیام پرداخت به {notified} برنده ارسال شد.", show_alert=True)

# =========================================================================
# Locker Settlement List Handler (درخواست‌های تسویه کمد)
# =========================================================================

@router.callback_query((F.data == "admin_locker_settlement_list") | (F.data.startswith("admin_lockers_settlements")))
async def handle_locker_settlements_list(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    try:
        await callback.answer()
    except Exception:
        pass

    try:
        async with async_session() as session:
            stmt = (
                select(LockerApplication)
                .options(
                    selectinload(LockerApplication.user),
                    selectinload(LockerApplication.partner_user),
                    selectinload(LockerApplication.locker)
                )
                .where(LockerApplication.status == 'settlement_requested')
                .order_by(LockerApplication.id.desc())
            )
            result = await session.execute(stmt)
            apps = result.scalars().all()

            back_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 بازگشت", callback_data="admin_subpanel_lockers")]
            ])

            if not apps:
                empty_text = "📋 در حال حاضر هیچ درخواست تسویه‌ای ثبت نشده است."
                try:
                    await callback.message.edit_text(empty_text, reply_markup=back_keyboard)
                except Exception:
                    await callback.message.answer(empty_text, reply_markup=back_keyboard)
                return

            text_lines = ["📋 <b>لیست درخواست‌های تسویه کمد:</b>\n"]
            buttons = []

            for app in apps:
                user = app.user
                u_name = user.full_name if user and user.full_name else "نامشخص"
                u_sid = user.student_id if user and user.student_id else "-"
                locker = app.locker
                locker_num = locker.locker_number if locker else "نامشخص"

                app_text = f"👤 دانشجو: {html.escape(u_name)} ({u_sid})\n"
                if app.is_pair or app.partner_user or app.partner_student_id:
                    partner = app.partner_user
                    p_name = partner.full_name if partner else (app.partner_full_name or "هم‌گروهی")
                    p_sid = partner.student_id if partner else (app.partner_student_id or "-")
                    app_text += f"👥 هم‌گروهی: {html.escape(p_name)} ({p_sid})\n"
                app_text += f"🚪 شماره کمد: {locker_num}\n"
                text_lines.append(app_text)

                buttons.append([
                    InlineKeyboardButton(
                        text=f"✅ تأیید تسویه {u_name}",
                        callback_data=f"approve_settle:{app.id}"
                    )
                ])

            buttons.append([
                InlineKeyboardButton(text="🔙 بازگشت", callback_data="admin_subpanel_lockers")
            ])

            full_text = "\n".join(text_lines)
            markup = InlineKeyboardMarkup(inline_keyboard=buttons)
            try:
                await callback.message.edit_text(full_text, reply_markup=markup, parse_mode="HTML")
            except Exception:
                await callback.message.answer(full_text, reply_markup=markup, parse_mode="HTML")
    except Exception as e:
        print(f"Error in settlement handler: {e}")
        await callback.message.answer(f"خطا در دریافت اطلاعات: {e}")


@router.callback_query(F.data.startswith("approve_settle:"))
async def handle_approve_settle(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    try:
        await callback.answer()
    except Exception:
        pass

    parts = callback.data.split(":")
    if len(parts) < 2 or not parts[1].isdigit():
        try:
            await callback.answer("شناسه درخواست نامعتبر است.", show_alert=True)
        except Exception:
            pass
        return

    app_id = int(parts[1])
    async with async_session() as session:
        app = await session.get(LockerApplication, app_id)
        if not app or app.status == 'settled':
            try:
                await callback.answer("این درخواست قبلاً تسویه شده است.", show_alert=True)
            except Exception:
                pass
            return

        # Load user and locker
        user = await session.get(User, app.user_id_1)
        locker_id = getattr(app, 'locker_id', None) or app.allocated_locker_id
        locker = await session.get(Locker, locker_id) if locker_id else None

        # Update application and locker status
        app.status = 'settled'
        locker_num = "-"
        if locker:
            locker_num = locker.locker_number
            locker.status = 'available'
            locker.allocated_user_id = None
            locker.allocated_partner_user_id = None
            locker.key_settled = True

        await session.commit()

        # Notify admin
        user_name = user.full_name if user and user.full_name else "دانشجو"
        try:
            await callback.answer(f"تسویه کمد {locker_num} برای {user_name} با موفقیت ثبت شد ✅", show_alert=True)
        except Exception:
            pass

        # Notify student via bot
        student_tid = getattr(user, 'telegram_id', None) or (user.id if user else None)
        if user and student_tid:
            try:
                await callback.bot.send_message(
                    student_tid,
                    f"✅ تسویه حساب کمد شما (شماره {locker_num}) با موفقیت انجام شد و تحویل گرفته شد.\nبا تشکر از همکاری شما!"
                )
            except Exception as e:
                print(f"Could not notify student: {e}")

        # Notify partner via bot (if pair)
        if app.user_id_2:
            partner = await session.get(User, app.user_id_2)
            partner_tid = getattr(partner, 'telegram_id', None) or (partner.id if partner else None)
            if partner and partner_tid:
                try:
                    await callback.bot.send_message(
                        partner_tid,
                        f"✅ تسویه حساب کمد شما (شماره {locker_num}) با موفقیت انجام شد و تحویل گرفته شد.\nبا تشکر از همکاری شما!"
                    )
                except Exception as e:
                    print(f"Could not notify partner: {e}")

        # Refresh the settlements list message
        await handle_locker_settlements_list(callback)

# =========================================================================
# Pending Payment Receipts Management (فیش‌های واریزی در انتظار تأیید)
# =========================================================================

@router.callback_query(F.data == "admin_lockers_pending_receipts")
async def cb_admin_lockers_pending_receipts(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        stmt = (
            select(LockerApplication)
            .options(
                selectinload(LockerApplication.user),
                selectinload(LockerApplication.partner_user)
            )
            .where(
                or_(
                    LockerApplication.status.in_(["payment_submitted", "payment_pending"]),
                    (LockerApplication.receipt_file_id.is_not(None) & LockerApplication.status.in_(["winner_pending_payment", "applied", "pending"]))
                )
            )
            .order_by(LockerApplication.id.asc())
        )
        res = await session.execute(stmt)
        pending_apps = res.scalars().all()

    if not pending_apps:
        await callback.answer("در حال حاضر هیچ فیش پرداختی در انتظار بررسی نیست.", show_alert=True)
        return

    await callback.answer()
    await callback.message.answer(
        f"📋 <b>تعداد {len(pending_apps)} فیش واریزی در انتظار بررسی:</b>",
        parse_mode="HTML"
    )

    for app in pending_apps:
        u1 = app.user
        u2 = app.partner_user
        u1_name = u1.full_name if u1 else "نامشخص"
        u1_sid = u1.student_id if u1 else "-"
        date_str = app.created_at.strftime("%Y/%m/%d %H:%M") if app.created_at else "-"

        caption = (
            f"💳 <b>فیش واریزی کمد (شناسه: #{app.id})</b>\n\n"
            f"👤 <b>متقاضی:</b> {html.escape(u1_name)} (<code>{u1_sid}</code>)\n"
        )
        if app.is_pair or u2 or app.partner_student_id:
            u2_name = u2.full_name if u2 else (app.partner_full_name or "همگروهی")
            u2_sid = u2.student_id if u2 else (app.partner_student_id or "-")
            caption += f"👥 <b>همگروهی:</b> {html.escape(u2_name)} (<code>{u2_sid}</code>)\n"
        caption += (
            f"▫️ <b>نوع کمد:</b> {'دونفره' if app.is_pair else 'تک‌نفره'}\n"
            f"💰 <b>مبلغ مقرر:</b> ۲۳۰,۰۰۰ تومان\n"
            f"📅 <b>تاریخ ثبت:</b> {date_str}\n\n"
            "جهت بررسی و تخصیص کمد انتخاب فرمایید:"
        )

        kb = get_admin_receipt_approval_keyboard(app.id)
        photo_id = app.receipt_file_id or app.receipt_photo_file_id
        if photo_id:
            try:
                await bot.send_photo(
                    chat_id=callback.from_user.id,
                    photo=photo_id,
                    caption=caption,
                    reply_markup=kb,
                    parse_mode="HTML"
                )
                continue
            except Exception:
                pass

        await bot.send_message(
            chat_id=callback.from_user.id,
            text=caption,
            reply_markup=kb,
            parse_mode="HTML"
        )

@router.callback_query(F.data.startswith("approve_receipt:") | F.data.startswith("locker_receipt_approve:"))
async def cb_admin_approve_receipt(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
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

        if app.status == "key_delivered" and app.allocated_locker_id:
            await callback.answer("این فیش قبلاً تأیید و کمد به آن تخصیص یافته است.", show_alert=True)
            return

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

@router.callback_query(F.data.startswith("reject_receipt:") | F.data.startswith("locker_receipt_reject:"))
async def cb_admin_reject_receipt(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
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

# Manual Locker Allocation
@router.callback_query(F.data == "admin_manual_locker")
async def cb_admin_manual_locker(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_manual_locker_student)
    await callback.message.answer(
        "🗄️ **تخصیص دستی کمد به دانشجو**\n\n"
        "لطفاً **شماره دانشجویی** متقاضی را ارسال نمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_manual_locker_student, F.text)
async def process_manual_locker_student(message: Message, state: FSMContext):
    student_id = message.text.strip()
    async with async_session_factory() as session:
        stmt = select(User).where(User.student_id == student_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

    if not user:
        await message.answer("❌ کاربری با این شماره دانشجویی یافت نشد. مجدداً ارسال فرمایید:")
        return

    await state.update_data(manual_user_id=user.id, manual_user_name=user.full_name)
    await state.set_state(AdminStates.waiting_for_manual_locker_num)
    await message.answer(f"دانشجو: **{user.full_name}**\n\nاکنون **شماره کمد** مورد نظر را وارد نمایید:")

@router.message(AdminStates.waiting_for_manual_locker_num, F.text)
async def process_manual_locker_num(message: Message, state: FSMContext):
    locker_num = message.text.strip()
    data = await state.get_data()
    user_id = data.get("manual_user_id")

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.locker_number == locker_num)
        res = await session.execute(stmt)
        locker = res.scalars().first()

        if not locker:
            await message.answer("❌ کمدی با این شماره در سیستم تعریف نشده است.")
            return

        locker.status = "allocated"
        locker.allocated_user_id = user_id
        locker.key_settled = False
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ کمد شماره `{locker_num}` با موفقیت به {data.get('manual_user_name')} تخصیص داده شد.",
        reply_markup=get_main_menu_keyboard(is_admin=True)
    )

# =========================================================================
# Feature 1: View Applicants (فهرست متقاضیان کمد)
# =========================================================================

@router.callback_query(F.data.startswith("admin_lockers_manage_applicants"))
async def cb_admin_lockers_manage_applicants(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    parts = callback.data.split(":")
    page = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
    per_page = 10

    # ONLY pending/unprocessed candidates:
    # Explicitly exclude winners ('winner', 'winner_pending_payment', 'payment_pending', 'payment_submitted', 'key_delivered', 'allocated'),
    # reserves ('reserve'), and inactive/lost/rejected/cancelled/deleted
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
        empty_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏆 مشاهده فهرست برندگان", callback_data="admin_lockers_winners:1")],
            [InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")]
        ])
        msg = "ℹ️ هیچ متقاضی جدید یا در انتظار قرعه‌کشی کمد در سامانه وجود ندارد."
        try:
            await callback.message.edit_text(msg, reply_markup=empty_kb)
        except Exception:
            await callback.message.answer(msg, reply_markup=empty_kb)
        await callback.answer()
        return

    total_count = len(all_apps)
    total_pages = max(1, math.ceil(total_count / per_page))
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    current_batch = all_apps[start_idx:start_idx + per_page]

    status_fa = {
        'applied': 'در انتظار قرعه‌کشی',
        'pending': 'در انتظار قرعه‌کشی',
    }

    text_lines = [
        f"👥 <b>فهرست متقاضیان کمد (در انتظار قرعه‌کشی)</b> (صفحه {page} از {total_pages})",
        f"📊 متقاضیان در انتظار قرعه‌کشی: {total_count} نفر\n"
    ]

    for idx, app in enumerate(current_batch, start=start_idx + 1):
        u1 = app.user
        u2 = app.partner_user
        u1_name = u1.full_name if u1 else "نامشخص"
        u1_sid = u1.student_id if u1 else "-"
        st_text = status_fa.get(app.status, app.status)
        date_str = app.created_at.strftime("%Y/%m/%d %H:%M") if app.created_at else "-"

        item = f"<b>{idx}. نام سرگروه:</b> {html.escape(u1_name)} | <b>شماره دانشجویی:</b> <code>{u1_sid}</code>"
        if app.is_pair or u2 or app.partner_student_id:
            u2_name = u2.full_name if u2 else (app.partner_full_name or "هم‌گروهی")
            u2_sid = u2.student_id if u2 else (app.partner_student_id or "-")
            item += f"\n   👥 <b>نفر دوم:</b> {html.escape(u2_name)} | <b>شماره دانشجویی:</b> <code>{u2_sid}</code>"
        item += f"\n   📌 <b>وضعیت:</b> {st_text}"
        item += f"\n   📅 <b>تاریخ ثبت‌نام:</b> {date_str}"
        text_lines.append(item)

    msg_text = "\n\n".join(text_lines)

    buttons = []
    # Delete buttons for each applicant in this batch
    for idx, app in enumerate(current_batch, start=start_idx + 1):
        u1_name = app.user.full_name if app.user else "متقاضی"
        buttons.append([
            InlineKeyboardButton(
                text=f"🗑️ حذف متقاضی ردیف {idx} ({u1_name[:12]})",
                callback_data=f"delete_applicant:{app.id}:{page}"
            )
        ])

    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="◀️ صفحه قبل", callback_data=f"admin_lockers_manage_applicants:{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"📄 {page} از {total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="صفحه بعد ▶️", callback_data=f"admin_lockers_manage_applicants:{page + 1}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton(text="🏆 فهرست برندگان و وضعیت واریز", callback_data="admin_lockers_winners:1")])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")])

    try:
        await callback.message.edit_text(msg_text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")
    except Exception:
        await callback.message.answer(msg_text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.startswith("delete_applicant:"))
async def cb_delete_applicant(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    parts = callback.data.split(":")
    if len(parts) < 2 or not parts[1].isdigit():
        await callback.answer("شناسه درخواست نامعتبر است.", show_alert=True)
        return

    app_id = int(parts[1])
    page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1

    async with async_session_factory() as session:
        stmt = select(LockerApplication).where(LockerApplication.id == app_id)
        res = await session.execute(stmt)
        app = res.scalar_one_or_none()

        if not app:
            await callback.answer("❌ متقاضی یافت نشد یا قبلاً حذف شده است.", show_alert=True)
            return

        # If the application is already linked to an allocated locker, reset the locker's status to 'available' and clear its allocation
        if app.allocated_locker_id:
            lk_stmt = select(Locker).where(Locker.id == app.allocated_locker_id)
            lk = (await session.execute(lk_stmt)).scalar_one_or_none()
            if lk:
                lk.status = "available"
                lk.allocated_user_id = None
                lk.allocated_partner_user_id = None
                lk.current_owner_info = None

        # Check if any locker is allocated to user 1 or user 2
        user_ids = [app.user_id_1]
        if app.user_id_2:
            user_ids.append(app.user_id_2)

        if app.partner_student_id:
            pu_stmt = select(User).where(User.student_id == app.partner_student_id)
            pu = (await session.execute(pu_stmt)).scalars().first()
            if pu and pu.id not in user_ids:
                user_ids.append(pu.id)

        user_lk_stmt = select(Locker).where(
            or_(
                Locker.allocated_user_id.in_(user_ids),
                Locker.allocated_partner_user_id.in_(user_ids)
            )
        )
        extra_lockers = (await session.execute(user_lk_stmt)).scalars().all()
        for lk in extra_lockers:
            lk.status = "available"
            lk.allocated_user_id = None
            lk.allocated_partner_user_id = None
            lk.current_owner_info = None

        await session.delete(app)
        await session.commit()

    await callback.answer("✅ متقاضی با موفقیت از سیستم حذف شد.", show_alert=True)

    # Refresh or re-render the applicant list
    callback.data = f"admin_lockers_manage_applicants:{page}"
    await cb_admin_lockers_manage_applicants(callback)

# =========================================================================
# Feature 1.1: View Winners (فهرست برندگان کمد و وضعیت واریز)
# =========================================================================

@router.callback_query(F.data.startswith("admin_lockers_winners"))
async def cb_admin_lockers_winners(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    parts = callback.data.split(":")
    page = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
    per_page = 10

    winner_statuses = [
        'winner', 'winner_pending_payment', 'payment_pending',
        'payment_submitted', 'key_delivered', 'allocated'
    ]

    async with async_session_factory() as session:
        stmt = (
            select(LockerApplication)
            .options(
                selectinload(LockerApplication.user),
                selectinload(LockerApplication.partner_user),
                selectinload(LockerApplication.locker)
            )
            .where(LockerApplication.status.in_(winner_statuses))
            .order_by(LockerApplication.id.desc())
        )
        res = await session.execute(stmt)
        all_winners = res.scalars().all()

    if not all_winners:
        empty_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👥 فهرست متقاضیان", callback_data="admin_lockers_manage_applicants:1")],
            [InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")]
        ])
        msg = "ℹ️ در حال حاضر هیچ برنده‌ای در سامانه ثبت نشده است."
        try:
            await callback.message.edit_text(msg, reply_markup=empty_kb)
        except Exception:
            await callback.message.answer(msg, reply_markup=empty_kb)
        await callback.answer()
        return

    total_count = len(all_winners)
    total_pages = max(1, math.ceil(total_count / per_page))
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    current_batch = all_winners[start_idx:start_idx + per_page]

    status_fa = {
        'winner_pending_payment': '⏳ در انتظار واریز هزینه',
        'winner': '⏳ در انتظار واریز هزینه',
        'payment_submitted': '💳 فیش ارسال شده (در انتظار تأیید)',
        'payment_pending': '💳 فیش ارسال شده (در انتظار تأیید)',
        'key_delivered': '🔑 کلید تحویل شده',
        'allocated': '✅ کمد واگذار شده'
    }

    text_lines = [
        f"🏆 <b>فهرست برندگان کمد و وضعیت واریز</b> (صفحه {page} از {total_pages})",
        f"📊 مجموع برندگان: {total_count} نفر\n"
    ]

    for idx, app in enumerate(current_batch, start=start_idx + 1):
        u1 = app.user
        u2 = app.partner_user
        u1_name = u1.full_name if u1 else "نامشخص"
        u1_sid = u1.student_id if u1 else "-"
        st_text = status_fa.get(app.status, app.status)
        date_str = app.created_at.strftime("%Y/%m/%d %H:%M") if app.created_at else "-"

        item = f"<b>{idx}. برنده:</b> {html.escape(u1_name)} | <b>شماره دانشجویی:</b> <code>{u1_sid}</code>"
        if app.is_pair or u2 or app.partner_student_id:
            u2_name = u2.full_name if u2 else (app.partner_full_name or "هم‌گروهی")
            u2_sid = u2.student_id if u2 else (app.partner_student_id or "-")
            item += f"\n   👥 <b>هم‌گروهی:</b> {html.escape(u2_name)} | <code>{u2_sid}</code>"
        if app.locker:
            item += f"\n   🚪 <b>کمد تخصیص‌یافته:</b> شماره <code>{app.locker.locker_number}</code>"
        item += f"\n   📌 <b>وضعیت:</b> {st_text}"
        if app.receipt_file_id:
            item += " | 🧾 <i>فیش پیوست شده</i>"
        text_lines.append(item)

    msg_text = "\n\n".join(text_lines)

    buttons = []
    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="◀️ صفحه قبل", callback_data=f"admin_lockers_winners:{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"📄 {page} از {total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="صفحه بعد ▶️", callback_data=f"admin_lockers_winners:{page + 1}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton(text="👥 فهرست متقاضیان (در انتظار قرعه‌کشی)", callback_data="admin_lockers_manage_applicants:1")])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")])

    try:
        await callback.message.edit_text(msg_text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")
    except Exception:
        await callback.message.answer(msg_text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")
    await callback.answer()

# =========================================================================
# Feature 2: Previous Owner Management (مدیریت صاحب قبلی کمد)
# =========================================================================

async def send_or_edit_locker_card(target, locker_id: int, is_edit: bool = True):
    async with async_session_factory() as session:
        stmt = (
            select(Locker)
            .options(
                selectinload(Locker.allocated_user),
                selectinload(Locker.allocated_partner)
            )
            .where(Locker.id == locker_id)
        )
        res = await session.execute(stmt)
        locker = res.scalars().first()

    if not locker:
        if is_edit and isinstance(target, CallbackQuery):
            await target.answer("کمد یافت نشد.", show_alert=True)
        elif isinstance(target, Message):
            await target.answer("کمد یافت نشد.")
        return

    status_fa = {
        "available": "آزاد و آماده واگذاری",
        "allocated": "واگذار شده به دانشجو",
        "maintenance": "در دست تعمیر"
    }.get(locker.status, locker.status)

    owners = []
    if locker.allocated_user:
        owners.append(f"{html.escape(locker.allocated_user.full_name or '')} ({locker.allocated_user.student_id})")
    if locker.allocated_partner:
        owners.append(f"{html.escape(locker.allocated_partner.full_name or '')} ({locker.allocated_partner.student_id})")
    if locker.current_owner_info and locker.current_owner_info.strip():
        owners_str = html.escape(locker.current_owner_info)
    elif owners:
        owners_str = " و ".join(owners)
    else:
        owners_str = "ندارد (کمد خالی است)"

    key_str = "تسویه شده (نزد شورا)" if locker.key_settled else "در اختیار دانشجو ⚠️"

    cap_str = "دونفره (اشتراکی)" if locker.capacity == 2 else "تک‌نفره"
    lottery_str = "بله ✅" if locker.is_in_lottery else "خیر ❌"
    loc_str = locker.location if (locker.location and locker.location.strip() and locker.location != "-") else "تنظیم نشده"

    msg_text = (
        f"🚪 <b>کارت مشخصات کمد شماره {locker.locker_number}</b>\n\n"
        f"▫️ <b>موقعیت:</b> {loc_str}\n"
        f"▫️ <b>ظرفیت:</b> {cap_str}\n"
        f"▫️ <b>حضور در قرعه‌کشی:</b> {lottery_str}\n"
        f"▫️ <b>وضعیت واگذاری:</b> {status_fa}\n"
        f"▫️ <b>صاحب فعلی:</b> {owners_str}\n"
        f"▫️ <b>وضعیت کلید:</b> {key_str}\n"
        f"▫️ <b>صاحب قبلی:</b> {locker.previous_owner_info or 'ثبت نشده'}\n"
    )

    kb = get_admin_locker_details_keyboard(locker)

    if is_edit and isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(msg_text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            await target.message.answer(msg_text, reply_markup=kb, parse_mode="HTML")
    elif isinstance(target, Message):
        await target.answer(msg_text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("admin_lockers_manage_numbers"))
async def cb_admin_lockers_manage_numbers(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return

    parts = callback.data.split(":")
    page = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
    per_page = 10

    async with async_session_factory() as session:
        stmt = select(Locker).order_by(Locker.locker_number.asc())
        res = await session.execute(stmt)
        lockers = res.scalars().all()

    if not lockers:
        await callback.message.answer("هیچ کمدی در سامانه ثبت نشده است.")
        await callback.answer()
        return

    total_count = len(lockers)
    total_pages = max(1, math.ceil(total_count / per_page))
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    current_batch = lockers[start_idx:start_idx + per_page]

    buttons = []
    status_icon = {
        "available": "🟢",
        "allocated": "🔴",
        "maintenance": "🟡"
    }
    for l in current_batch:
        icon = status_icon.get(l.status, "⚪️")
        prev = f" (سابق: {l.previous_owner_info[:15]})" if l.previous_owner_info else ""
        btn_text = f"{icon} کمد {l.locker_number}{prev}"
        buttons.append([InlineKeyboardButton(text=btn_text, callback_data=f"admin_locker_card:{l.id}")])

    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="◀️ صفحه قبل", callback_data=f"admin_lockers_manage_numbers:{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"📄 {page} از {total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="صفحه بعد ▶️", callback_data=f"admin_lockers_manage_numbers:{page + 1}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کمدها", callback_data="admin_subpanel_lockers")])

    msg_text = (
        f"🚪 <b>مدیریت شماره‌ها و سوابق کمدها</b> (صفحه {page} از {total_pages})\n\n"
        "جهت مشاهده جزئیات کمد یا ویرایش صاحب قبلی، روی کمد مورد نظر کلیک فرمایید:"
    )
    try:
        await callback.message.edit_text(msg_text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")
    except Exception:
        await callback.message.answer(msg_text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")
    await callback.answer()

@router.callback_query(F.data.startswith("admin_locker_card:"))
async def cb_admin_locker_card(callback: CallbackQuery):
    await callback.answer()
    if not is_admin_user(callback.from_user.id):
        return
    locker_id = int(callback.data.split(":")[1])
    await send_or_edit_locker_card(callback, locker_id, is_edit=True)

@router.callback_query(F.data.startswith("toggle_cap:") | F.data.startswith("admin_locker_toggle_cap:") | F.data.startswith("admin_toggle_locker_capacity:"))
async def cb_toggle_cap(callback: CallbackQuery):
    await callback.answer()
    if not is_admin_user(callback.from_user.id):
        return

    parts = callback.data.split(":")
    if len(parts) < 2 or not parts[1].isdigit():
        return
    locker_id = int(parts[1])

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()
        if not locker:
            await callback.answer("کمد یافت نشد.", show_alert=True)
            return

        locker.capacity = 2 if (locker.capacity or 1) == 1 else 1
        await session.commit()

    await send_or_edit_locker_card(callback, locker_id, is_edit=True)

@router.callback_query(F.data.startswith("edit_loc:") | F.data.startswith("admin_locker_edit_loc:"))
async def cb_edit_loc(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    if not is_admin_user(callback.from_user.id):
        return

    parts = callback.data.split(":")
    if len(parts) < 2 or not parts[1].isdigit():
        return
    locker_id = int(parts[1])

    await state.update_data(locker_id=locker_id)
    await state.set_state(AdminLockerStates.waiting_for_location)

    await callback.message.answer(
        "لطفاً موقعیت مکانی جدید کمد را ارسال کنید (مثلاً: طبقه اول - راهرو شرقی):",
        reply_markup=get_cancel_reply_keyboard()
    )

@router.message(AdminLockerStates.waiting_for_location, F.text)
async def process_edit_location(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    locker_id = data.get("locker_id")

    if not locker_id:
        await state.clear()
        await message.answer("خطا در بازیابی کمد. لطفاً مجدداً اقدام فرمایید.", reply_markup=get_admin_lockers_subpanel_keyboard())
        return

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()

        if not locker:
            await state.clear()
            await message.answer("کمد یافت نشد.", reply_markup=get_admin_lockers_subpanel_keyboard())
            return

        if text == "حذف":
            locker.location = "-"
        else:
            locker.location = text

        await session.commit()

    await state.clear()
    await message.answer("✅ موقعیت مکانی کمد با موفقیت به‌روزرسانی شد.")
    await send_or_edit_locker_card(message, locker_id, is_edit=False)

@router.callback_query(F.data.startswith("toggle_lottery:") | F.data.startswith("admin_locker_toggle_lottery:"))
async def cb_toggle_lottery(callback: CallbackQuery):
    await callback.answer()
    if not is_admin_user(callback.from_user.id):
        return

    parts = callback.data.split(":")
    if len(parts) < 2 or not parts[1].isdigit():
        return
    locker_id = int(parts[1])

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()
        if not locker:
            await callback.answer("کمد یافت نشد.", show_alert=True)
            return

        locker.is_in_lottery = not bool(locker.is_in_lottery)
        await session.commit()

    await send_or_edit_locker_card(callback, locker_id, is_edit=True)

@router.callback_query(F.data.startswith("edit_prev_owner:"))
async def cb_edit_prev_owner(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    locker_id = int(callback.data.split(":")[1])
    await state.update_data(locker_id=locker_id)
    await state.set_state(AdminLockerStates.waiting_for_previous_owner)

    await callback.message.answer(
        "لطفاً نام، شماره دانشجویی یا مشخصات صاحب قبلی کمد را وارد کنید (جهت حذف عبارت 'حذف' را بفرستید):",
        reply_markup=get_cancel_reply_keyboard()
    )
    await callback.answer()

@router.message(AdminLockerStates.waiting_for_previous_owner, F.text)
async def process_edit_previous_owner(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    locker_id = data.get("locker_id")

    if not locker_id:
        await state.clear()
        await message.answer("خطا در بازیابی کمد. لطفاً مجدداً اقدام فرمایید.", reply_markup=get_admin_lockers_subpanel_keyboard())
        return

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()

        if not locker:
            await state.clear()
            await message.answer("کمد یافت نشد.", reply_markup=get_admin_lockers_subpanel_keyboard())
            return

        if text == "حذف":
            locker.previous_owner_info = None
        else:
            locker.previous_owner_info = text

        await session.commit()

    await state.clear()
    await message.answer("✅ اطلاعات صاحب قبلی کمد با موفقیت به‌روزرسانی شد.")
    # Refresh the locker view card
    await send_or_edit_locker_card(message, locker_id, is_edit=False)

# =========================================================================
# Feature: Current Owner Management (مدیریت و ویرایش صاحب فعلی کمد)
# =========================================================================

def _normalize_std_id(s: str) -> str:
    """Normalize Persian and Arabic digits to English digits for student ID."""
    if not s:
        return ""
    persian_digits = "۰۱۲۳۴۵۶۷۸۹"
    arabic_digits = "٠١٢٣٤٥٦٧٨٩"
    res = s.strip()
    for i in range(10):
        res = res.replace(persian_digits[i], str(i)).replace(arabic_digits[i], str(i))
    return res

@router.callback_query(F.data.startswith("admin_edit_locker_owner:"))
async def cb_admin_edit_locker_owner(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    parts = callback.data.split(":")
    if len(parts) < 2 or not parts[1].isdigit():
        return
    locker_id = int(parts[1])

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()
        if not locker:
            await callback.answer("کمد یافت نشد.", show_alert=True)
            return
        capacity = locker.capacity or 1
        locker_number = locker.locker_number

    await state.clear()
    await state.update_data(locker_id=locker_id, capacity=capacity, locker_number=locker_number)
    await state.set_state(EditLockerOwnerStates.waiting_owner1_name)

    cap_text = "دو نفره" if capacity == 2 else "تک‌نفره"
    prompt = (
        f"🚪 <b>ویرایش صاحب کمد شماره {locker_number}</b> (ظرفیت: {cap_text})\n\n"
        "👤 لطفاً <b>نام و نام خانوادگی نفر اول</b> را ارسال کنید:\n"
        "(یا برای انصراف روی لغو کلیک کنید)"
    )
    await callback.message.answer(
        prompt,
        reply_markup=get_edit_locker_owner_prompt_keyboard(locker_id),
        parse_mode="HTML"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("admin_clear_locker_owner:"))
async def cb_admin_clear_locker_owner(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    parts = callback.data.split(":")
    if len(parts) < 2 or not parts[1].isdigit():
        return
    locker_id = int(parts[1])

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()
        if not locker:
            await callback.answer("کمد یافت نشد.", show_alert=True)
            return

        locker.current_owner_info = None
        locker.allocated_user_id = None
        locker.allocated_partner_user_id = None
        locker.status = "available"
        locker.is_in_lottery = True
        await session.commit()

    await state.clear()
    await callback.answer("✅ کمد با موفقیت تخلیه شد.", show_alert=True)
    await send_or_edit_locker_card(callback, locker_id, is_edit=True)

@router.callback_query(F.data.startswith("admin_cancel_edit_owner:"))
async def cb_admin_cancel_edit_owner(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    parts = callback.data.split(":")
    locker_id = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    await state.clear()
    await callback.answer("عملیات لغو شد.")
    if locker_id:
        await send_or_edit_locker_card(callback, locker_id, is_edit=True)

@router.message(EditLockerOwnerStates.waiting_owner1_name, F.text)
async def process_edit_owner1_name(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    locker_id = data.get("locker_id")

    if text in ["/cancel", "انصراف", "لغو", "🔙 بازگشت", "بازگشت"]:
        await state.clear()
        await message.answer("❌ عملیات ویرایش صاحب کمد لغو شد.")
        if locker_id:
            await send_or_edit_locker_card(message, locker_id, is_edit=False)
        return

    await state.update_data(owner1_name=text)
    await state.set_state(EditLockerOwnerStates.waiting_owner1_std_id)

    prompt = "🔢 لطفاً <b>شماره دانشجویی نفر اول</b> را ارسال کنید:"
    await message.answer(
        prompt,
        reply_markup=get_edit_locker_owner_prompt_keyboard(locker_id) if locker_id else None,
        parse_mode="HTML"
    )

@router.message(EditLockerOwnerStates.waiting_owner1_std_id, F.text)
async def process_edit_owner1_std_id(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    locker_id = data.get("locker_id")
    capacity = data.get("capacity", 1)
    name1 = data.get("owner1_name", "")

    if text in ["/cancel", "انصراف", "لغو", "🔙 بازگشت", "بازگشت"]:
        await state.clear()
        await message.answer("❌ عملیات ویرایش صاحب کمد لغو شد.")
        if locker_id:
            await send_or_edit_locker_card(message, locker_id, is_edit=False)
        return

    std_id1 = _normalize_std_id(text)
    await state.update_data(owner1_std_id=std_id1)

    if capacity == 1:
        async with async_session_factory() as session:
            stmt = select(Locker).where(Locker.id == locker_id)
            res = await session.execute(stmt)
            locker = res.scalars().first()
            if not locker:
                await state.clear()
                await message.answer("کمد یافت نشد.")
                return

            u_stmt = select(User).where(User.student_id == std_id1)
            u_res = await session.execute(u_stmt)
            user1 = u_res.scalars().first()

            locker.allocated_user_id = user1.id if user1 else None
            locker.allocated_partner_user_id = None
            locker.current_owner_info = f"{name1} ({std_id1})"
            locker.status = "allocated"
            locker.is_in_lottery = False
            await session.commit()

        await state.clear()
        await message.answer("✅ مشخصات صاحب کمد با موفقیت ثبت شد.")
        await send_or_edit_locker_card(message, locker_id, is_edit=False)
    else:
        await state.set_state(EditLockerOwnerStates.waiting_owner2_name)
        prompt = (
            "👥 این کمد <b>ظرفیت دو نفره</b> دارد.\n"
            "لطفاً <b>نام و نام خانوادگی نفر دوم</b> را ارسال کنید:\n"
            "(اگر کمد فعلاً فقط یک صاحب دارد، عبارت «هیچکدام» را ارسال کنید)"
        )
        await message.answer(
            prompt,
            reply_markup=get_edit_locker_owner_prompt_keyboard(locker_id) if locker_id else None,
            parse_mode="HTML"
        )

@router.message(EditLockerOwnerStates.waiting_owner2_name, F.text)
async def process_edit_owner2_name(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    locker_id = data.get("locker_id")
    name1 = data.get("owner1_name", "")
    std_id1 = data.get("owner1_std_id", "")

    if text in ["/cancel", "انصراف", "لغو", "🔙 بازگشت", "بازگشت"]:
        await state.clear()
        await message.answer("❌ عملیات ویرایش صاحب کمد لغو شد.")
        if locker_id:
            await send_or_edit_locker_card(message, locker_id, is_edit=False)
        return

    norm_text = text.lower().replace(" ", "")
    if norm_text in ["هیچکدام", "none", "-", "ندارد", "هیچ", "تک‌نفره"]:
        # Single owner for double locker
        async with async_session_factory() as session:
            stmt = select(Locker).where(Locker.id == locker_id)
            res = await session.execute(stmt)
            locker = res.scalars().first()
            if not locker:
                await state.clear()
                await message.answer("کمد یافت نشد.")
                return

            u_stmt = select(User).where(User.student_id == std_id1)
            u_res = await session.execute(u_stmt)
            user1 = u_res.scalars().first()

            locker.allocated_user_id = user1.id if user1 else None
            locker.allocated_partner_user_id = None
            locker.current_owner_info = f"{name1} ({std_id1})"
            locker.status = "allocated"
            locker.is_in_lottery = False
            await session.commit()

        await state.clear()
        await message.answer("✅ مشخصات صاحب کمد (تک‌نفره) با موفقیت ثبت شد.")
        await send_or_edit_locker_card(message, locker_id, is_edit=False)
    else:
        await state.update_data(owner2_name=text)
        await state.set_state(EditLockerOwnerStates.waiting_owner2_std_id)
        prompt = "🔢 لطفاً <b>شماره دانشجویی نفر دوم</b> را ارسال کنید:"
        await message.answer(
            prompt,
            reply_markup=get_edit_locker_owner_prompt_keyboard(locker_id) if locker_id else None,
            parse_mode="HTML"
        )

@router.message(EditLockerOwnerStates.waiting_owner2_std_id, F.text)
async def process_edit_owner2_std_id(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    locker_id = data.get("locker_id")
    name1 = data.get("owner1_name", "")
    std_id1 = data.get("owner1_std_id", "")
    name2 = data.get("owner2_name", "")

    if text in ["/cancel", "انصراف", "لغو", "🔙 بازگشت", "بازگشت"]:
        await state.clear()
        await message.answer("❌ عملیات ویرایش صاحب کمد لغو شد.")
        if locker_id:
            await send_or_edit_locker_card(message, locker_id, is_edit=False)
        return

    std_id2 = _normalize_std_id(text)

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()
        if not locker:
            await state.clear()
            await message.answer("کمد یافت نشد.")
            return

        u1_stmt = select(User).where(User.student_id == std_id1)
        u1_res = await session.execute(u1_stmt)
        user1 = u1_res.scalars().first()

        u2_stmt = select(User).where(User.student_id == std_id2)
        u2_res = await session.execute(u2_stmt)
        user2 = u2_res.scalars().first()

        locker.allocated_user_id = user1.id if user1 else None
        locker.allocated_partner_user_id = user2.id if user2 else None
        locker.current_owner_info = f"{name1} ({std_id1}) و {name2} ({std_id2})"
        locker.status = "allocated"
        locker.is_in_lottery = False
        await session.commit()

    await state.clear()
    await message.answer("✅ مشخصات هر دو صاحب کمد با موفقیت ثبت شد.")
    await send_or_edit_locker_card(message, locker_id, is_edit=False)

# =========================================================================
# Feature 3: Excel Export (خروجی اکسل کمدها)
# =========================================================================

@router.callback_query(F.data == "admin_export_lockers")
async def cb_admin_export_lockers(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    await callback.answer("در حال ساخت فایل اکسل...")
    try:
        stream = await export_lockers_to_excel()
        document = BufferedInputFile(file=stream.getvalue(), filename="گزارش_کمدهای_شورای_صنفی.xlsx")
        await callback.message.answer_document(
            document=document,
            caption="📊 گزارش جامع کمدهای دانشکده"
        )
    except Exception as e:
        await callback.message.answer(f"❌ خطا در ایجاد فایل اکسل کمدها: {html.escape(str(e))}")

# =========================================================================
# Sub-Panel 3: Professors & Pamphlets (📑 پنل مدیریت اساتید و جزوات)
# =========================================================================

@router.callback_query(F.data == "admin_subpanel_professors")
async def cb_admin_subpanel_professors(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    if settings.is_locker_admin(callback.from_user.id):
        await callback.answer("⛔ شما تنها به بخشهای احراز هویت و کمدها دسترسی دارید.", show_alert=True)
        return
    await state.clear()
    text = (
        "📑 **پنل اختصاصی مدیریت اساتید و جزوات درسی**\n\n"
        "از این بخش می‌توانید جزوات را مشاهده، ویرایش، حذف یا فایل PDF آن را تعویض کرده "
        "و جزوات جدید اساتید را به کانال مخزن اضافه فرمایید:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_admin_professors_subpanel_keyboard(), parse_mode="Markdown")
    except Exception:
        await callback.message.answer(text, reply_markup=get_admin_professors_subpanel_keyboard(), parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data.startswith("admin_prof_list_all:"))
async def cb_admin_prof_list_all(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    page = int(callback.data.split(":")[1])
    per_page = 6

    async with async_session_factory() as session:
        stmt = select(Pamphlet).order_by(Pamphlet.professor_name.asc(), Pamphlet.id.desc())
        res = await session.execute(stmt)
        pamphlets = res.scalars().all()

    if not pamphlets:
        await callback.answer("هیچ جزوه‌ای در سامانه بارگذاری نشده است.", show_alert=True)
        return

    total_pages = max(1, math.ceil(len(pamphlets) / per_page))
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    page_pamphlets = pamphlets[start_idx:start_idx + per_page]

    buttons = []
    for p in page_pamphlets:
        buttons.append([
            InlineKeyboardButton(
                text=f"👨‍🏫 {p.professor_name} - {p.title[:20]}",
                callback_data=f"admin_pamphlet_card:{p.id}"
            )
        ])

    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="◀️ صفحه قبل", callback_data=f"admin_prof_list_all:{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"📄 {page} از {total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="صفحه بعد ▶️", callback_data=f"admin_prof_list_all:{page + 1}"))
    buttons.append(nav_row)
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل اساتید", callback_data="admin_subpanel_professors")])

    text = (
        "📋 **فهرست کلیه کتب و جزوات اساتید:**\n\n"
        "جهت ویرایش مشخصات، تعویض فایل یا حذف روی جزوه کلیک فرمایید:"
    )
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="Markdown")
    await callback.answer()

@router.callback_query(F.data.startswith("admin_pamphlet_card:"))
async def cb_admin_pamphlet_card(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    pamphlet_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(Pamphlet).where(Pamphlet.id == pamphlet_id)
        res = await session.execute(stmt)
        p = res.scalars().first()

    if not p:
        await callback.answer("جزوه یافت نشد!", show_alert=True)
        return

    text = (
        f"📑 **مدیریت جزوه آموزشی**\n\n"
        f"👨‍🏫 **نام استاد:** {p.professor_name}\n"
        f"🎓 **نام درس:** {p.course_name}\n"
        f"📄 **عنوان فایل:** {p.title}\n"
        f"📁 **نام سند:** {p.file_name or '-'}\n"
        f"🆔 **شناسه کانال مخزن:** `{p.storage_channel_id}`\n\n"
        "اقدام مورد نظر را انتخاب نمایید:"
    )
    await callback.message.edit_text(
        text,
        reply_markup=get_pamphlet_management_keyboard(p.id),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("admin_pamphlet_edit:"))
async def cb_admin_pamphlet_edit(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    p_id = int(callback.data.split(":")[1])
    await state.update_data(edit_pamphlet_id=p_id)
    await state.set_state(AdminStates.waiting_for_pamphlet_edit)
    await callback.message.answer(
        "✏️ **ویرایش مشخصات جزوه:**\n\n"
        "لطفاً نام استاد، نام درس و عنوان جزوه را با خط تیره وارد فرمایید:\n"
        "*(مثال: دکتر توحیدخواه - سیگنال و سیستم - جزوه دست‌نویس)*",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_pamphlet_edit, F.text)
async def process_pamphlet_edit(message: Message, state: FSMContext):
    text = message.text.strip()
    data = await state.get_data()
    p_id = data.get("edit_pamphlet_id")

    parts = [p.strip() for p in text.split("-")]
    if len(parts) < 2:
        await message.answer("⚠️ لطفاً حداقل نام استاد و نام درس را با خط تیره (-) تفکیک فرمایید:")
        return

    prof = parts[0]
    course = parts[1]
    title = parts[2] if len(parts) > 2 else f"جزوه {course}"

    async with async_session_factory() as session:
        stmt = select(Pamphlet).where(Pamphlet.id == p_id)
        res = await session.execute(stmt)
        p = res.scalars().first()
        if p:
            p.professor_name = prof
            p.course_name = course
            p.title = title
            await session.commit()

    await state.clear()
    await message.answer(
        f"✅ جزوه با موفقیت ویرایش شد:\nاستاد: {prof}\nدرس: {course}\nعنوان: {title}",
        reply_markup=get_main_menu_keyboard(is_admin=True)
    )

@router.callback_query(F.data.startswith("admin_pamphlet_replace:"))
async def cb_admin_pamphlet_replace(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    p_id = int(callback.data.split(":")[1])
    await state.update_data(replace_pamphlet_id=p_id)
    await state.set_state(AdminStates.waiting_for_pamphlet_replace_file)
    await callback.message.answer(
        "🔄 **تعویض فایل PDF جزوه:**\n\n"
        "لطفاً فایل PDF جدید را به صورت Document ارسال فرمایید تا جایگزین نسخه قبلی در مخزن شود:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_pamphlet_replace_file, F.document)
async def process_pamphlet_replace_doc(message: Message, state: FSMContext, bot: Bot):
    doc: Document = message.document
    data = await state.get_data()
    p_id = data.get("replace_pamphlet_id")

    try:
        # Forward to storage channel
        try:
            sent_msg = await bot.send_document(
                chat_id=settings.STORAGE_CHANNEL_ID,
                document=doc.file_id,
                caption=f"📄 تعویض فایل جزوه شناسه {p_id}"
            )
            storage_msg_id = sent_msg.message_id
            storage_chan_id = settings.STORAGE_CHANNEL_ID
        except Exception:
            storage_msg_id = 0
            storage_chan_id = message.chat.id

        async with async_session_factory() as session:
            stmt = select(Pamphlet).where(Pamphlet.id == p_id)
            res = await session.execute(stmt)
            p = res.scalars().first()
            if p:
                p.file_id = doc.file_id
                p.file_name = doc.file_name
                p.storage_message_id = storage_msg_id
                p.storage_channel_id = storage_chan_id
                await session.commit()

        await message.answer("✅ فایل جزوه با موفقیت در مخزن ابری جایگزین گردید.", reply_markup=get_main_menu_keyboard(is_admin=True))
    finally:
        await state.clear()

@router.callback_query(F.data.startswith("admin_pamphlet_del_confirm:"))
async def cb_admin_pamphlet_del_confirm(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    p_id = int(callback.data.split(":")[1])
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🗑️ بله، جزوه حذف شود", callback_data=f"admin_pamphlet_del_exec:{p_id}"),
                InlineKeyboardButton(text="🔙 انصراف", callback_data=f"admin_pamphlet_card:{p_id}")
            ]
        ]
    )
    await callback.message.edit_text("⚠️ آیا از حذف این جزوه از مخزن آموزشی اطمینان دارید؟", reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data.startswith("admin_pamphlet_del_exec:"))
async def cb_admin_pamphlet_del_exec(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    p_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(Pamphlet).where(Pamphlet.id == p_id)
        res = await session.execute(stmt)
        p = res.scalars().first()
        if p:
            await session.delete(p)
            await session.commit()

    await callback.answer("جزوه با موفقیت حذف گردید.", show_alert=True)
    callback.data = "admin_prof_list_all:1"
    await cb_admin_prof_list_all(callback)

# Add Pamphlet Flow
@router.callback_query(F.data == "admin_add_pamphlet")
async def cb_admin_add_pamphlet(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_pamphlet_prof)
    await callback.message.answer(
        "➕ **بارگذاری جزوه جدید استاد**\n\n"
        "لطفاً **نام استاد** را وارد فرمایید (مثال: دکتر توحیدخواه):",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_pamphlet_prof, F.text)
async def process_pamphlet_prof(message: Message, state: FSMContext):
    await state.update_data(pamphlet_prof=message.text.strip())
    await state.set_state(AdminStates.waiting_for_pamphlet_course)
    await message.answer("🎓 لطفاً **نام درس** را وارد فرمایید (مثال: سیگنال و سیستم):")

@router.message(AdminStates.waiting_for_pamphlet_course, F.text)
async def process_pamphlet_course(message: Message, state: FSMContext):
    await state.update_data(pamphlet_course=message.text.strip())
    await state.set_state(AdminStates.waiting_for_pamphlet_title)
    await message.answer("📄 لطفاً **عنوان جزوه** را وارد فرمایید (مثال: اسلایدهای فصل اول):")

@router.message(AdminStates.waiting_for_pamphlet_title, F.text)
async def process_pamphlet_title(message: Message, state: FSMContext):
    await state.update_data(pamphlet_title=message.text.strip())
    await state.set_state(AdminStates.waiting_for_pamphlet_doc)
    await message.answer("📁 لطفاً **فایل سند (Document/PDF)** جزوه را ارسال فرمایید:")

@router.message(AdminStates.waiting_for_pamphlet_doc, F.document)
async def process_pamphlet_file(message: Message, state: FSMContext, bot: Bot):
    doc: Document = message.document
    data = await state.get_data()
    prof = data.get("pamphlet_prof")
    course = data.get("pamphlet_course")
    title = data.get("pamphlet_title")

    try:
        try:
            sent_msg = await bot.send_document(
                chat_id=settings.STORAGE_CHANNEL_ID,
                document=doc.file_id,
                caption=f"📄 **{title}**\n👨‍🏫 {prof} | 🎓 {course}"
            )
            storage_msg_id = sent_msg.message_id
            storage_chan_id = settings.STORAGE_CHANNEL_ID
        except Exception:
            storage_msg_id = 0
            storage_chan_id = message.chat.id

        async with async_session_factory() as session:
            pamphlet = Pamphlet(
                professor_name=prof,
                course_name=course,
                title=title,
                storage_channel_id=storage_chan_id,
                storage_message_id=storage_msg_id,
                file_id=doc.file_id,
                file_name=doc.file_name
            )
            session.add(pamphlet)
            await session.commit()

        await message.answer(
            f"✅ **جزوه جدید با موفقیت در مخزن ثبت شد:**\n\n"
            f"👨‍🏫 استاد: {prof}\n"
            f"🎓 درس: {course}\n"
            f"📄 عنوان: {title}",
            reply_markup=get_main_menu_keyboard(is_admin=True),
            parse_mode="Markdown"
        )
    finally:
        await state.clear()

@router.message(AdminStates.waiting_for_pamphlet_doc)
async def process_pamphlet_invalid_file(message: Message):
    await message.answer("⚠️ لطفاً فایل را به صورت سند (Document / PDF) ارسال فرمایید (یا «🔙 بازگشت» را لمس کنید):")

# =========================================================================
# Sub-Panel 4: User Verification & Management (👥 پنل مدیریت کاربران)
# =========================================================================

@router.callback_query((F.data == "admin_subpanel_users") | (F.data == "admin_verify_students"))
async def cb_admin_subpanel_users(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.clear()
    text = (
        "👥 **پنل اختصاصی مدیریت کاربران و احراز هویت**\n\n"
        "از این بخش می‌توانید مدارک هویتی در صف بررسی را تأیید/رد نمایید، "
        "فهرست دانشجویان تأیید شده را مشاهده، پرونده‌ها را جستجو، ویرایش یا حذف فرمایید:"
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_admin_users_subpanel_keyboard(), parse_mode="Markdown")
    except Exception:
        await callback.message.answer(text, reply_markup=get_admin_users_subpanel_keyboard(), parse_mode="Markdown")
    await callback.answer()

# Fix Bug #7: User Verification (checking User.is_verified == False)
async def send_pending_user_card(target, bot: Bot, user: User, pending_count: int, has_next: bool, next_uid: int):
    full_name_clean = html.escape(user.full_name or "بدون نام")
    student_id_clean = html.escape(str(user.student_id or "ثبت نشده"))
    username_clean = html.escape(str(user.username or "ندارد"))
    date_str = user.created_at.strftime('%Y/%m/%d') if user.created_at else '-'
    card_note = "" if user.card_photo_file_id else "\n⚠️ <b>وضعیت تصویر:</b> بدون تصویر کارت (نیاز به پیگیری)"

    caption = (
        "📋 <b>بررسی مدارک و هویت دانشجو (در صف بررسی شورا):</b>\n\n"
        f"👤 <b>نام و نام خانوادگی:</b> {full_name_clean}\n"
        f"🎓 <b>شماره دانشجویی:</b> <code>{student_id_clean}</code>\n"
        f"🆔 <b>شناسه تلگرام:</b> <code>{user.id}</code>\n"
        f"🌐 <b>نام کاربری:</b> @{username_clean}\n"
        f"📅 <b>تاریخ ثبت درخواست:</b> {date_str}\n"
        f"⏳ <b>تعداد باقی‌مانده در صف:</b> {pending_count} نفر"
        f"{card_note}\n\n"
        "لطفاً وضعیت احراز هویت دانشجو را تعیین فرمایید:"
    )
    kb = get_pending_verification_keyboard(user.id, has_next=has_next, next_user_id=next_uid)

    if user.card_photo_file_id:
        if isinstance(target, CallbackQuery):
            await target.message.answer_photo(photo=user.card_photo_file_id, caption=caption, reply_markup=kb, parse_mode="HTML")
        else:
            await target.answer_photo(photo=user.card_photo_file_id, caption=caption, reply_markup=kb, parse_mode="HTML")
    else:
        if isinstance(target, CallbackQuery):
            await target.message.answer(caption, reply_markup=kb, parse_mode="HTML")
        else:
            await target.answer(caption, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data == "admin_pending_verifications")
async def cb_admin_pending_verifications(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return

    async with async_session_factory() as session:
        # Bug #7 Fix: Check is_verified == False regardless of strict status/step
        stmt = (
            select(User)
            .where(User.is_verified == False, User.id.not_in(settings.admin_id_list or [0]))
            .order_by(User.created_at.asc())
        )
        res = await session.execute(stmt)
        pending_users = res.scalars().all()

    if not pending_users:
        await callback.answer("✅ هیچ مدرکی در انتظار بررسی وجود ندارد. تمامی متقاضیان تعیین تکلیف شده‌اند.", show_alert=True)
        return

    await callback.answer()
    first_user = pending_users[0]
    has_next = len(pending_users) > 1
    next_uid = pending_users[1].id if has_next else 0
    await send_pending_user_card(callback, bot, first_user, len(pending_users), has_next, next_uid)

@router.callback_query(F.data.startswith("admin_verify_view:"))
async def cb_admin_verify_view(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return
    target_uid = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        stmt = (
            select(User)
            .where(User.is_verified == False, User.id.not_in(settings.admin_id_list or [0]))
            .order_by(User.created_at.asc())
        )
        res = await session.execute(stmt)
        pending_users = res.scalars().all()

    user = next((u for u in pending_users if u.id == target_uid), None)
    if not user:
        if pending_users:
            user = pending_users[0]
        else:
            await callback.answer("هیچ دانشجوی در انتظار دیگری وجود ندارد.", show_alert=True)
            return

    idx = pending_users.index(user)
    has_next = (idx + 1 < len(pending_users))
    next_uid = pending_users[idx + 1].id if has_next else 0
    await callback.answer()
    await send_pending_user_card(callback, bot, user, len(pending_users), has_next, next_uid)

@router.callback_query(F.data.startswith("admin_verify_accept:"))
async def cb_admin_verify_accept(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return
    target_user_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(User).where(User.id == target_user_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        if not user:
            await callback.answer("کاربر یافت نشد!", show_alert=True)
            return

        user.is_verified = True
        user.status = "approved"

        # Check / sync pre-existing locker (imported from Excel)
        pre_locker = None
        if user.student_id:
            pre_locker = await sync_user_with_preexisting_lockers(session, user.id, user.student_id)

        await session.commit()

        next_stmt = (
            select(User)
            .where(User.is_verified == False, User.id.not_in(settings.admin_id_list or [0]))
            .order_by(User.created_at.asc())
        )
        remaining_pending = (await session.execute(next_stmt)).scalars().all()

    await callback.answer("✅ دانشجو تأیید شد.")

    try:
        accept_text = (
            "🎉 **تبریک! هویت و مدارک دانشجویی شما با موفقیت تأیید شد.**\n\n"
            "هم‌اکنون دسترسی شما به کلیه خدمات شورای صنفی شامل کتابخانه، ثبت‌نام کمد و جزوات اساتید فعال است."
        )
        if pre_locker:
            accept_text += (
                f"\n\n🚪 **توجه:** با بررسی سوابق، کمد شماره **{pre_locker.locker_number}** (طبقه {pre_locker.floor}) که قبلاً تحویل گرفته بودید به حساب تلگرام شما متصل شد."
            )
        await bot.send_message(
            chat_id=target_user_id,
            text=accept_text,
            reply_markup=get_main_menu_keyboard(is_admin=False),
            parse_mode="Markdown"
        )
    except Exception:
        pass

    if remaining_pending:
        next_u = remaining_pending[0]
        has_next = len(remaining_pending) > 1
        next_uid = remaining_pending[1].id if has_next else 0
        await send_pending_user_card(callback, bot, next_u, len(remaining_pending), has_next, next_uid)
    else:
        await callback.message.answer("🎉 **تمامی مدارک در انتظار با موفقیت تعیین تکلیف شدند.**", reply_markup=get_admin_users_subpanel_keyboard())

@router.callback_query(F.data.startswith("admin_verify_reject:"))
async def cb_admin_verify_reject(callback: CallbackQuery, bot: Bot):
    if not is_admin_user(callback.from_user.id):
        return
    target_user_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(User).where(User.id == target_user_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        if user:
            user.is_verified = False
            user.status = "rejected"
            await session.commit()

        next_stmt = (
            select(User)
            .where(User.is_verified == False, User.id.not_in(settings.admin_id_list or [0]))
            .order_by(User.created_at.asc())
        )
        remaining_pending = (await session.execute(next_stmt)).scalars().all()

    await callback.answer("❌ مدارک دانشجو رد شد.")

    try:
        await bot.send_message(
            chat_id=target_user_id,
            text=(
                "❌ **اطلاعیه شورای صنفی دانشکده مهندسی پزشکی**\n\n"
                "دانشجوی گرامی، متأسفانه مدرک ارسالی شما مورد تأیید قرار نگرفت.\n"
                "لطفاً با ارسال مجدد دستور /start مشخصات و تصویر خوانای کارت دانشجویی خود را ارسال فرمایید."
            ),
            parse_mode="Markdown"
        )
    except Exception:
        pass

    if remaining_pending:
        next_u = remaining_pending[0]
        has_next = len(remaining_pending) > 1
        next_uid = remaining_pending[1].id if has_next else 0
        await send_pending_user_card(callback, bot, next_u, len(remaining_pending), has_next, next_uid)
    else:
        await callback.message.answer("🎉 تمامی مدارک تعیین تکلیف شدند.", reply_markup=get_admin_users_subpanel_keyboard())

# Approved Students List
@router.callback_query(F.data.startswith("admin_users_approved_list:"))
async def cb_admin_users_approved_list(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    page = int(callback.data.split(":")[1])
    per_page = 6

    async with async_session_factory() as session:
        stmt = select(User).where(User.is_verified == True).order_by(User.full_name.asc())
        res = await session.execute(stmt)
        users = res.scalars().all()

    if not users:
        await callback.answer("هیچ دانشجوی تأیید شده‌ای در سامانه وجود ندارد.", show_alert=True)
        return

    total_pages = max(1, math.ceil(len(users) / per_page))
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * per_page
    page_users = users[start_idx:start_idx + per_page]

    buttons = []
    for u in page_users:
        buttons.append([
            InlineKeyboardButton(
                text=f"👤 {u.full_name or 'بدون نام'} ({u.student_id or '-'})",
                callback_data=f"admin_user_card:{u.id}"
            )
        ])

    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="◀️ صفحه قبل", callback_data=f"admin_users_approved_list:{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"📄 {page} از {total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="صفحه بعد ▶️", callback_data=f"admin_users_approved_list:{page + 1}"))
    buttons.append(nav_row)
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کاربران", callback_data="admin_subpanel_users")])

    text = "✅ **فهرست دانشجویان تأیید شده شورای صنفی:**\nجهت مشاهده جزئیات پرونده و ویرایش کلیک فرمایید:"
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="Markdown")
    await callback.answer()

# Student Search
@router.callback_query(F.data == "admin_user_search_start")
async def cb_admin_user_search_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_user_search)
    await callback.message.answer(
        "🔍 **جستجوی پرونده دانشجو:**\n\n"
        "لطفاً نام، نام خانوادگی یا شماره دانشجویی مورد نظر را وارد فرمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_user_search, F.text)
async def process_user_search(message: Message, state: FSMContext):
    q_text = message.text.strip()
    q = f"%{q_text}%"

    async with async_session_factory() as session:
        stmt = select(User).where(or_(User.full_name.ilike(q), User.student_id.ilike(q))).limit(10)
        res = await session.execute(stmt)
        users = res.scalars().all()

    await state.clear()

    if not users:
        await message.answer(
            f"❌ کاربری با مشخصات «{q_text}» یافت نشد.",
            reply_markup=get_main_menu_keyboard(is_admin=True)
        )
        return

    if len(users) == 1:
        # Show directly
        u = users[0]
        await show_single_user_card(message, u)
    else:
        buttons = []
        for u in users:
            status_emoji = "✅" if u.is_verified else "⏳"
            buttons.append([
                InlineKeyboardButton(
                    text=f"{status_emoji} {u.full_name} ({u.student_id})",
                    callback_data=f"admin_user_card:{u.id}"
                )
            ])
        buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کاربران", callback_data="admin_subpanel_users")])
        await message.answer(
            f"🔍 **نتایج جستجو برای «{q_text}»:**",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            parse_mode="Markdown"
        )

async def show_single_user_card(target, user: User):
    async with async_session_factory() as session:
        l_stmt = select(BookLoan).where(BookLoan.user_id == user.id, BookLoan.status.in_(["borrowed", "frozen"]))
        active_loans = (await session.execute(l_stmt)).scalars().all()

        lk_stmt = select(Locker).where(or_(Locker.allocated_user_id == user.id, Locker.allocated_partner_user_id == user.id))
        locker = (await session.execute(lk_stmt)).scalars().first()

    status_str = "✅ تأیید شده" if user.is_verified else f"⏳ {user.status}"
    locker_str = f"کمد شماره {locker.locker_number}" if locker else "ندارد"
    loans_str = f"{len(active_loans)} مورد" if active_loans else "ندارد"

    fn_esc = html.escape(user.full_name or "نامشخص")
    sid_esc = html.escape(str(user.student_id or "نامشخص"))
    un_esc = html.escape(str(user.username or "ندارد"))

    text = (
        f"👤 <b>پرونده دانشجویی:</b>\n\n"
        f"▫️ <b>نام و نام خانوادگی:</b> {fn_esc}\n"
        f"▫️ <b>شماره دانشجویی:</b> <code>{sid_esc}</code>\n"
        f"▫️ <b>شناسه تلگرام:</b> <code>{user.id}</code>\n"
        f"▫️ <b>نام کاربری:</b> @{un_esc}\n"
        f"▫️ <b>وضعیت عضویت:</b> {status_str}\n"
        f"▫️ <b>امانات فعال کتاب:</b> {loans_str}\n"
        f"▫️ <b>کمد واگذار شده:</b> {locker_str}\n"
        f"▫️ <b>تاریخ ثبت‌نام:</b> {user.created_at.strftime('%Y/%m/%d') if user.created_at else '-'}\n"
    )
    kb = get_user_management_keyboard(user.id, user.is_verified)
    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            await target.message.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")

@router.callback_query(F.data.startswith("admin_user_card:"))
async def cb_admin_user_card(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    u_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.id == u_id))).scalars().first()

    if not user:
        await callback.answer("کاربر یافت نشد!", show_alert=True)
        return

    await show_single_user_card(callback, user)
    await callback.answer()

@router.callback_query(F.data.startswith("admin_user_edit_name:"))
async def cb_admin_user_edit_name(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    u_id = int(callback.data.split(":")[1])
    await state.update_data(target_user_id=u_id)
    await state.set_state(AdminStates.waiting_for_user_edit_name)
    await callback.message.answer(
        "✏️ لطفاً **نام و نام خانوادگی جدید** دانشجو را ارسال فرمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_user_edit_name, F.text)
async def process_user_edit_name(message: Message, state: FSMContext):
    new_name = message.text.strip()
    data = await state.get_data()
    u_id = data.get("target_user_id")

    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.id == u_id))).scalars().first()
        if user:
            user.full_name = new_name
            await session.commit()

    await state.clear()
    await message.answer(f"✅ نام دانشجو با موفقیت به «{new_name}» تغییر یافت.", reply_markup=get_main_menu_keyboard(is_admin=True))

@router.callback_query(F.data.startswith("admin_user_edit_sid:"))
async def cb_admin_user_edit_sid(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    u_id = int(callback.data.split(":")[1])
    await state.update_data(target_user_id=u_id)
    await state.set_state(AdminStates.waiting_for_user_edit_sid)
    await callback.message.answer(
        "✏️ لطفاً **شماره دانشجویی جدید** دانشجو را وارد فرمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_user_edit_sid, F.text)
async def process_user_edit_sid(message: Message, state: FSMContext):
    sid = message.text.strip()
    data = await state.get_data()
    u_id = data.get("target_user_id")

    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.id == u_id))).scalars().first()
        if user:
            user.student_id = sid
            await session.commit()

    await state.clear()
    await message.answer(f"✅ شماره دانشجویی با موفقیت به «{sid}» به روز شد.", reply_markup=get_main_menu_keyboard(is_admin=True))

@router.callback_query(F.data.startswith("admin_user_toggle_verify:"))
async def cb_admin_user_toggle_verify(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    u_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.id == u_id))).scalars().first()
        if user:
            user.is_verified = not user.is_verified
            user.status = "approved" if user.is_verified else "rejected"
            await session.commit()

    await callback.answer("وضعیت عضویت کاربر تغییر یافت.")
    await cb_admin_user_card(callback)

@router.callback_query(F.data.startswith("admin_user_del_confirm:"))
async def cb_admin_user_del_confirm(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    u_id = int(callback.data.split(":")[1])
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🗑️ بله، کاربر به طور کامل حذف شود", callback_data=f"admin_user_del_exec:{u_id}"),
                InlineKeyboardButton(text="🔙 انصراف", callback_data=f"admin_user_card:{u_id}")
            ]
        ]
    )
    await callback.message.edit_text(
        "⚠️ **هشدار حذف قطعی دانشجو از سامانه:**\n\n"
        "با حذف دانشجو، کلیه امانات فعال آزاد شده و کمد واگذارشده به او تخلیه می‌گردد. آیا اطمینان دارید؟",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("admin_user_del_exec:"))
async def cb_admin_user_del_exec(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    u_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.id == u_id))).scalars().first()
        if not user:
            await callback.answer("کاربر یافت نشد!", show_alert=True)
            return

        # 1. Release active book loans
        l_stmt = select(BookLoan).where(BookLoan.user_id == u_id, BookLoan.status.in_(["borrowed", "frozen"]))
        loans = (await session.execute(l_stmt)).scalars().all()
        for loan in loans:
            b_stmt = select(Book).where(Book.id == loan.book_id)
            book = (await session.execute(b_stmt)).scalars().first()
            if book:
                book.available_quantity += 1
            await session.delete(loan)

        # 2. Release lockers
        lk_stmt = select(Locker).where(or_(Locker.allocated_user_id == u_id, Locker.allocated_partner_user_id == u_id))
        lockers = (await session.execute(lk_stmt)).scalars().all()
        for lk in lockers:
            if lk.allocated_user_id == u_id:
                lk.allocated_user_id = None
            if lk.allocated_partner_user_id == u_id:
                lk.allocated_partner_user_id = None
            if not lk.allocated_user_id and not lk.allocated_partner_user_id:
                lk.status = "available"

        # 3. Delete user
        await session.delete(user)
        await session.commit()

    await callback.answer("✅ دانشجو با موفقیت حذف شد و کلیه وابستگی‌های کتب و کمدها آزاد گردید.", show_alert=True)
    await cb_admin_subpanel_users(callback, FSMContext)

# =========================================================================
# 5. Comprehensive Settlement & Inquiry (استعلام جامع پرونده و تسویه حساب)
# =========================================================================

@router.callback_query(F.data == "admin_settle_search")
async def cb_admin_settle_search(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    if settings.is_locker_admin(callback.from_user.id):
        await callback.answer("⛔ شما تنها به بخشهای احراز هویت و کمدها دسترسی دارید.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_for_student_search)
    await callback.message.answer(
        "🔍 **استعلام جامع پرونده و تسویه حساب دانشجو**\n\n"
        "لطفاً **شماره دانشجویی** دانشجو را ارسال فرمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_student_search, F.text)
async def process_student_search(message: Message, state: FSMContext):
    student_id = message.text.strip()
    fa_digits = "۰۱۲۳۴۵۶۷۸۹"
    en_digits = "0123456789"
    student_id = student_id.translate(str.maketrans(fa_digits, en_digits)).replace(" ", "")

    async with async_session_factory() as session:
        stmt = select(User).where(User.student_id == student_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        if not user:
            await message.answer("❌ دانجویی با این شماره دانشجویی در سیستم یافت نشد. لطفاً مجدداً شماره معتبر وارد فرمایید:")
            return

        # Active physical loans
        l_stmt = (
            select(BookLoan, Book)
            .join(Book, BookLoan.book_id == Book.id)
            .where(
                BookLoan.user_id == user.id,
                BookLoan.status.in_(["frozen", "borrowed"]),
                BookLoan.is_settled == False
            )
        )
        l_res = await session.execute(l_stmt)
        active_loans = l_res.all()

        # Allocated lockers
        lk_stmt = select(Locker).where(
            or_(
                Locker.allocated_user_id == user.id,
                Locker.allocated_partner_user_id == user.id
            )
        )
        lk_res = await session.execute(lk_stmt)
        allocated_lockers = lk_res.scalars().all()

    await state.clear()

    text_lines = [
        f"📋 **پرونده استعلام وضعیت دانشجویی:**",
        f"👤 نام: **{user.full_name}** | شماره دانشجویی: `{user.student_id}`\n",
        "📚 **وضعیت امانات فیزیکی کتاب:**"
    ]
    buttons = []

    if active_loans:
        for loan, book in active_loans:
            text_lines.append(f"▫️ کتاب: **{book.title}** (وضعیت: {loan.status})")
            buttons.append([InlineKeyboardButton(text=f"📗 عودت و تسویه «{book.title[:15]}»", callback_data=f"admin_settle_book:{loan.id}")])
    else:
        text_lines.append("✅ هیچ بدهی کتاب فیزیکی ثبت نشده است.")

    text_lines.append("\n🗄️ **وضعیت کلید کمد:**")
    if allocated_lockers:
        for locker in allocated_lockers:
            key_status = "تحویل داده شده" if locker.key_settled else "⚠️ کلید در دست دانشجو"
            text_lines.append(f"▫️ کمد شماره: **{locker.locker_number}** (وضعیت کلید: {key_status})")
            if not locker.key_settled:
                buttons.append([InlineKeyboardButton(text=f"🔑 عودت کلید کمد {locker.locker_number}", callback_data=f"admin_settle_key:{locker.id}")])
    else:
        text_lines.append("✅ هیچ کمد یا کلیدی در تصرف دانشجو نیست.")

    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به منوی مدیریت", callback_data="admin_back_to_panel")])
    await message.answer(
        "\n".join(text_lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown"
    )

@router.callback_query(F.data.startswith("admin_settle_book:"))
async def cb_settle_book(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    loan_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(BookLoan).where(BookLoan.id == loan_id)
        res = await session.execute(stmt)
        loan = res.scalars().first()

        if loan:
            loan.status = "returned"
            loan.is_settled = True
            loan.returned_at = datetime.now(timezone.utc)
            # Restore stock
            b_stmt = select(Book).where(Book.id == loan.book_id)
            book = (await session.execute(b_stmt)).scalars().first()
            if book:
                book.available_quantity += 1

            # Check if user has any other unreturned books
            remaining_stmt = select(BookLoan).where(
                BookLoan.user_id == loan.user_id,
                BookLoan.status.in_(["frozen", "borrowed"]),
                BookLoan.id != loan_id
            )
            rem = (await session.execute(remaining_stmt)).scalars().first()
            if not rem:
                u_stmt = select(User).where(User.id == loan.user_id)
                u = (await session.execute(u_stmt)).scalars().first()
                if u:
                    u.has_unreturned_book = False

            await session.commit()

    await callback.answer("✅ کتاب با موفقیت عودت داده شد و موجودی انبار به روز گردید.", show_alert=True)
    await callback.message.delete()

@router.callback_query(F.data.startswith("admin_settle_key:"))
async def cb_settle_key(callback: CallbackQuery):
    if not is_admin_user(callback.from_user.id):
        return
    locker_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(Locker).where(Locker.id == locker_id)
        res = await session.execute(stmt)
        locker = res.scalars().first()

        if locker:
            locker.key_settled = True
            locker.status = "available"
            locker.allocated_user_id = None
            locker.allocated_partner_user_id = None
            await session.commit()

    await callback.answer("✅ کلید کمد تحویل گرفته شد و کمد آزاد گردید.", show_alert=True)
    await callback.message.delete()

# =========================================================================
# 6. Broadcast Announcement (ارسال پیام همگانی)
# =========================================================================

@router.callback_query(F.data == "admin_broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    if settings.is_locker_admin(callback.from_user.id):
        await callback.answer("⛔ شما تنها به بخشهای احراز هویت و کمدها دسترسی دارید.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_for_broadcast_text)
    await callback.message.answer(
        "📢 **ارسال پیام همگانی به کلیه دانشجویان دانشکده**\n\n"
        "لطفاً متن پیام مورد نظر را ارسال فرمایید (این پیام برای تمامی دانشجویان احراز هویت شده ارسال خواهد شد):",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_broadcast_text, F.text)
async def process_broadcast_text(message: Message, state: FSMContext, bot: Bot):
    broadcast_msg = message.text.strip()
    await state.clear()

    async with async_session_factory() as session:
        stmt = select(User.id).where(User.is_verified == True)
        res = await session.execute(stmt)
        user_ids = res.scalars().all()

    sent = 0
    failed = 0
    header = "📢 **اطلاعیه رسمی شورای صنفی دانشکده مهندسی پزشکی**\n\n"

    for uid in user_ids:
        try:
            await bot.send_message(chat_id=uid, text=header + broadcast_msg, parse_mode="Markdown")
            sent += 1
        except Exception:
            failed += 1

    await message.answer(
        f"✅ پیام همگانی با موفقیت ارسال گردید:\n"
        f"▫️ تعداد ارسال موفق: {sent} دانشجو\n"
        f"▫️ ارسال ناموفق (مسدود): {failed}",
        reply_markup=get_main_menu_keyboard(is_admin=True)
    )

# =========================================================================
# Add Donated / New Book Flow (Called from Library Subpanel)
# =========================================================================

@router.callback_query(F.data == "admin_add_book")
async def cb_admin_add_book(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_book_title)
    await callback.message.answer(
        "📚 **ثبت کتاب جدید در مخزن کتابخانه**\n\n"
        "لطفاً **عنوان کتاب** را وارد فرمایید (مثال: فیزیک هالیدی جلد ۱):",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_book_title, F.text)
async def process_book_title(message: Message, state: FSMContext):
    await state.update_data(book_title=message.text.strip())
    await state.set_state(AdminStates.waiting_for_book_author)
    await message.answer("✍️ لطفاً **نام نویسنده یا مترجم** را وارد فرمایید:")

@router.message(AdminStates.waiting_for_book_author, F.text)
async def process_book_author(message: Message, state: FSMContext):
    await state.update_data(book_author=message.text.strip())
    await state.set_state(AdminStates.waiting_for_book_category)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🧬 دروس مهندسی پزشکی", callback_data="addcat:bme_general")],
            [InlineKeyboardButton(text="📐 ریاضی و آمار", callback_data="addcat:math")],
            [InlineKeyboardButton(text="⚡ فیزیک", callback_data="addcat:physics")],
            [InlineKeyboardButton(text="📖 عمومی و معارف", callback_data="addcat:general")]
        ]
    )
    await message.answer("📂 لطفاً **شاخه درس** را انتخاب فرمایید:", reply_markup=kb)

@router.callback_query(AdminStates.waiting_for_book_category, F.data.startswith("addcat:"))
async def process_book_category(callback: CallbackQuery, state: FSMContext):
    cat = callback.data.split(":")[1]
    await state.update_data(book_category=cat)
    await state.set_state(AdminStates.waiting_for_book_course)
    await callback.message.answer("🎓 لطفاً **نام درس مربوطه** را وارد فرمایید (مثال: ریاضی ۱):")
    await callback.answer()

@router.message(AdminStates.waiting_for_book_course, F.text)
async def process_book_course(message: Message, state: FSMContext):
    await state.update_data(book_course=message.text.strip())
    await state.set_state(AdminStates.waiting_for_book_quantity)
    await message.answer("📦 لطفاً **تعداد نسخه‌های چاپی** را به عدد وارد فرمایید (مثال: 3):")

@router.message(AdminStates.waiting_for_book_quantity, F.text)
async def process_book_quantity(message: Message, state: FSMContext):
    qty_str = message.text.strip()
    fa_digits = "۰۱۲۳۴۵۶۷۸۹"
    en_digits = "0123456789"
    qty_str = qty_str.translate(str.maketrans(fa_digits, en_digits)).replace(" ", "")
    qty = int(qty_str) if qty_str.isdigit() else 1

    await state.update_data(book_quantity=qty)
    data = await state.get_data()

    async with async_session_factory() as session:
        book = Book(
            title=data.get("book_title"),
            author=data.get("book_author"),
            category=data.get("book_category", "general"),
            course_name=data.get("book_course"),
            total_quantity=qty,
            available_quantity=qty,
            has_digital=False
        )
        session.add(book)
        await session.commit()

    await state.clear()
    await message.answer(
        f"✅ **کتاب «{data.get('book_title')}» با موفقیت با {qty} نسخه در مخزن ثبت گردید.**",
        reply_markup=get_main_menu_keyboard(is_admin=True),
        parse_mode="Markdown"
    )

# Digital Book Search & Upload Flow
@router.callback_query(F.data == "admin_upload_digital_book")
async def cb_admin_upload_digital_book(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_digital_book_search)
    await callback.message.answer(
        "📚 **آپلود نسخه دیجیتال کتاب**\n\n"
        "لطفاً بخشی از **عنوان کتاب** مورد نظر را جهت جستجو وارد نمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_digital_book_search, F.text)
async def process_digital_book_search(message: Message, state: FSMContext):
    query = message.text.strip()
    async with async_session_factory() as session:
        stmt = select(Book).where(Book.title.ilike(f"%{query}%")).limit(10)
        res = await session.execute(stmt)
        books = res.scalars().all()

    if not books:
        await message.answer(f"❌ هیچ کتابی با عنوان شامل «{query}» یافت نشد. لطفاً عنوان دیگری را جستجو فرمایید:")
        return

    buttons = []
    for b in books:
        status_icon = "✅ (دارای PDF)" if b.has_digital else "⭕️ (بدون فایل)"
        buttons.append([
            InlineKeyboardButton(
                text=f"{b.title[:25]} {status_icon}",
                callback_data=f"admin_attach_pdf_to:{b.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به پنل کتابخانه", callback_data="admin_subpanel_library")])

    await message.answer(
        f"🔍 کتاب‌های منطبق با «{query}»:\nکتاب مورد نظر جهت الصاق یا تعویض PDF را انتخاب فرمایید:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

@router.callback_query(F.data.startswith("admin_attach_pdf_to:"))
async def cb_admin_attach_pdf_to(callback: CallbackQuery, state: FSMContext):
    if not is_admin_user(callback.from_user.id):
        return
    book_id = int(callback.data.split(":")[1])
    await state.update_data(digital_book_id=book_id)
    await state.set_state(AdminStates.waiting_for_digital_book_file)
    await callback.message.answer(
        "📄 **الصاق نسخه دیجیتال کتاب:**\n\n"
        "اکنون لطفاً **فایل سند (Document/PDF)** کتاب را ارسال فرمایید:",
        reply_markup=get_cancel_reply_keyboard(),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_digital_book_file, F.document)
async def process_digital_book_file(message: Message, state: FSMContext, bot: Bot):
    doc: Document = message.document
    data = await state.get_data()
    book_id = data.get("digital_book_id")

    try:
        try:
            sent_msg = await bot.send_document(
                chat_id=settings.STORAGE_CHANNEL_ID,
                document=doc.file_id,
                caption=f"📚 فایل دیجیتال کتاب شناسه {book_id}"
            )
            storage_msg_id = sent_msg.message_id
        except Exception:
            storage_msg_id = 0

        async with async_session_factory() as session:
            stmt = select(Book).where(Book.id == book_id)
            res = await session.execute(stmt)
            book = res.scalars().first()

            if book:
                book.has_digital = True
                book.digital_file_id = doc.file_id
                book.digital_message_id = storage_msg_id
                await session.commit()
                book_title = book.title
            else:
                book_title = "کتاب مورد نظر"

        await message.answer(
            f"✅ نسخه دیجیتال کتاب «**{book_title}**» با موفقیت در مخزن ثبت و الصاق گردید.",
            reply_markup=get_main_menu_keyboard(is_admin=True),
            parse_mode="Markdown"
        )
    finally:
        await state.clear()

@router.message(AdminStates.waiting_for_digital_book_file)
async def process_digital_book_invalid(message: Message):
    await message.answer("⚠️ لطفاً فایل را به صورت Document یا سند PDF ارسال فرمایید (یا «🔙 بازگشت» را لمس کنید):")
