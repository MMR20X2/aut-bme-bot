import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

"""
Library Module Handler.
Hierarchical course tree navigation, digital download, physical 72-hour freeze reservations,
and donation management.
"""
from datetime import datetime, timedelta, timezone
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select
from database.db import async_session_factory
from database.models import User, Book, BookLoan, is_global_borrowing_enabled
from keyboards.keyboards import (
    get_library_categories_keyboard,
    get_bme_subcategories_keyboard,
    get_math_courses_keyboard,
    get_physics_courses_keyboard,
    get_general_courses_keyboard,
    get_islamic_courses_keyboard,
    get_book_details_keyboard,
    get_cancel_reply_keyboard,
    get_main_menu_keyboard
)
from config import settings

router = Router()

class ReserveStates(StatesGroup):
    waiting_for_pickup_date = State()

class DonationStates(StatesGroup):
    waiting_for_title = State()
    waiting_for_author = State()
    waiting_for_category = State()
    waiting_for_course_name = State()
    waiting_for_quantity = State()
    waiting_for_edition = State()

# =========================================================================
# Entry Point & Category Navigation
# =========================================================================

@router.message(F.text == "📚 کتابخانه و امانت کتاب")
async def open_library_menu(message: Message):
    """ورود به بخش کتابخانه"""
    user_id = message.from_user.id
    async with async_session_factory() as session:
        stmt = select(User).where(User.id == user_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        if not user or not user.is_verified:
            await message.answer("⚠️ دسترسی مسدود است. لطفاً ابتدا با ارسال دستور /start احراز هویت نمایید.")
            return

    text = (
        "📚 **سامانه کتابخانه و بانک کتب شورای صنفی**\n\n"
        "در این بخش می‌توانید کتب مرجع، منابع درسی و کتب کمکی را به دو صورت دریافت نمایید:\n"
        "۱. 📥 **نسخه الکترونیکی (PDF):** دانلود مستقیم و نامحدود\n"
        "۲. 📦 **نسخه فیزیکی (امانت چاپی):** فریز و رزرو ۷۲ ساعته جهت تحویل حضوری در دفتر شورا\n\n"
        "لطفاً شاخه درسی مورد نظر خود را انتخاب نمایید:"
    )
    await message.answer(text, reply_markup=get_library_categories_keyboard(), parse_mode="Markdown")

@router.callback_query(F.data == "lib_back_to_cats")
async def cb_back_to_cats(callback: CallbackQuery):
    """بازگشت به شاخه‌های اصلی کتابخانه"""
    await callback.message.edit_text(
        "📚 لطفاً شاخه درسی مورد نظر خود را انتخاب نمایید:",
        reply_markup=get_library_categories_keyboard()
    )
    await callback.answer()

@router.callback_query(F.data == "lib_home")
async def cb_lib_home(callback: CallbackQuery):
    """خروج از منوی کتابخانه"""
    await callback.message.delete()
    await callback.answer()

@router.callback_query(F.data.startswith("lib_cat:"))
async def cb_library_category(callback: CallbackQuery):
    """مدیریت انتخاب شاخه اصلی دروس"""
    cat = callback.data.split(":")[1]

    if cat == "bme":
        await callback.message.edit_text(
            "🧬 **دروس تخصصی و پایه مهندسی پزشکی**\n\nلطفاً گرایش تحصیلی یا شاخه درس را انتخاب فرمایید:",
            reply_markup=get_bme_subcategories_keyboard(),
            parse_mode="Markdown"
        )
    elif cat == "math":
        await callback.message.edit_text(
            "📐 **دروس سرویس ریاضی و آمار**\n\nکتاب‌های موجود بر اساس درس:",
            reply_markup=get_math_courses_keyboard(),
            parse_mode="Markdown"
        )
    elif cat == "physics":
        await callback.message.edit_text(
            "⚡ **دروس سرویس فیزیک دانشگاهی**\n\nکتاب‌های موجود بر اساس درس:",
            reply_markup=get_physics_courses_keyboard(),
            parse_mode="Markdown"
        )
    elif cat == "general":
        await callback.message.edit_text(
            "📖 **دروس عمومی دانشگاهی**\n\nدرس مورد نظر را انتخاب فرمایید:",
            reply_markup=get_general_courses_keyboard(),
            parse_mode="Markdown"
        )
    elif cat == "islamic":
        await callback.message.edit_text(
            "🕌 **دروس معارف و اندیشه اسلامی**\n\nدرس مورد نظر را انتخاب فرمایید:",
            reply_markup=get_islamic_courses_keyboard(),
            parse_mode="Markdown"
        )
    await callback.answer()

# =========================================================================
# Course & Books Listing
# =========================================================================

@router.callback_query(F.data.startswith("lib_subcat:"))
async def cb_bme_subcat(callback: CallbackQuery):
    """نمایش کتب گرایش مهندسی پزشکی"""
    subcat = callback.data.split(":")[1]
    async with async_session_factory() as session:
        stmt = select(Book).where(Book.category == subcat)
        res = await session.execute(stmt)
        books = res.scalars().all()

    if not books:
        await callback.answer("هنوز کتابی در این گرایش ثبت نشده است.", show_alert=True)
        return

    buttons = []
    for b in books:
        status_icon = "🟢" if b.available_quantity > 0 else "🔴"
        buttons.append([
            InlineKeyboardButton(
                text=f"{status_icon} {b.title} (موجود: {b.available_quantity})",
                callback_data=f"book_view:{b.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به گرایش‌ها", callback_data="lib_cat:bme")])

    await callback.message.edit_text(
        "📖 کتب ثبت‌شده در این گرایش:\n(🟢 نسخه چاپی موجود | 🔴 فقط امانت رفته)",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("lib_course:"))
async def cb_course_books(callback: CallbackQuery):
    """نمایش کتاب‌های مربوط به یک درس خاص"""
    course_name = callback.data.split(":")[1]
    async with async_session_factory() as session:
        stmt = select(Book).where(Book.course_name.ilike(f"%{course_name}%"))
        res = await session.execute(stmt)
        books = res.scalars().all()

    if not books:
        await callback.answer(f"در حال حاضر کتابی برای درس {course_name} در انبار موجود نیست.", show_alert=True)
        return

    buttons = []
    for b in books:
        status_icon = "🟢" if b.available_quantity > 0 else "🔴"
        buttons.append([
            InlineKeyboardButton(
                text=f"{status_icon} {b.title} ({b.author})",
                callback_data=f"book_view:{b.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="🔙 بازگشت به دسته‌بندی‌ها", callback_data="lib_back_to_cats")])

    await callback.message.edit_text(
        f"📚 کتب موجود برای درس **{course_name}**:\nلطفاً برای مشاهده جزئیات و رزرو انتخاب فرمایید:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("book_view:"))
async def cb_book_view(callback: CallbackQuery):
    """نمایش مشخصات کامل کتاب و گزینه‌های دریافت"""
    book_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        stmt = select(Book).where(Book.id == book_id)
        res = await session.execute(stmt)
        book = res.scalars().first()
        is_global_open = await is_global_borrowing_enabled(session)

    if not book:
        await callback.answer("کتاب یافت نشد!", show_alert=True)
        return

    text = (
        f"📖 **عنوان کتاب:** {book.title}\n"
        f"✍️ **نویسنده/مترجم:** {book.author}\n"
        f"📑 **جلد:** {book.volume} | **ویرایش:** {book.edition}\n"
        f"🎓 **درس مربوطه:** {book.course_name}\n"
        f"📦 **موجودی فیزیکی:** {book.available_quantity} از {book.total_quantity} جلد\n"
        f"💾 **نسخه دیجیتال (PDF):** {'✅ موجود است' if book.has_digital else '❌ موجود نیست'}\n"
    )
    if book.is_donated and book.donated_by:
        text += f"🎁 **اهدایی از طرف:** {book.donated_by}\n"

    await callback.message.edit_text(
        text,
        reply_markup=get_book_details_keyboard(
            book.id,
            book.has_digital,
            book.available_quantity,
            is_borrowable=book.is_borrowable,
            is_global_enabled=is_global_open
        ),
        parse_mode="Markdown"
    )
    await callback.answer()

# =========================================================================
# Digital Download & Physical Freeze Reservation
# =========================================================================

@router.callback_query(F.data.startswith("book_dl:"))
async def cb_book_download(callback: CallbackQuery, bot: Bot):
    """دانلود نسخه الکترونیکی کتاب از کانال مخزن"""
    book_id = int(callback.data.split(":")[1])
    async with async_session_factory() as session:
        stmt = select(Book).where(Book.id == book_id)
        res = await session.execute(stmt)
        book = res.scalars().first()

    if not book or not book.has_digital:
        await callback.answer("نسخه دیجیتال این کتاب موجود نیست.", show_alert=True)
        return

    await callback.answer("در حال ارسال فایل...")

    # If digital_message_id is stored in storage channel, copy message
    if book.digital_message_id:
        try:
            await bot.copy_message(
                chat_id=callback.from_user.id,
                from_chat_id=settings.STORAGE_CHANNEL_ID,
                message_id=book.digital_message_id
            )
            return
        except Exception as e:
            print(f"Error copying message from storage: {e}")

    # If digital_file_id is available
    if book.digital_file_id:
        try:
            await bot.send_document(
                chat_id=callback.from_user.id,
                document=book.digital_file_id,
                caption=f"📥 **{book.title}** ({book.author})\nخدمتی از شورای صنفی دانشکده مهندسی پزشکی"
            )
            return
        except Exception as e:
            print(f"Error sending document: {e}")

    # If file is not yet uploaded to storage channel
    await bot.send_message(
        chat_id=callback.from_user.id,
        text=(
            f"ℹ️ فایل دیجیتال کتاب «{book.title}» در نوبت بارگذاری در کانال مخزن قرار دارد.\n"
            "به زودی از طریق کانال شورا در دسترس قرار خواهد گرفت."
        )
    )

@router.callback_query(F.data == "lib_borrowing_disabled")
async def cb_lib_borrowing_disabled(callback: CallbackQuery):
    await callback.answer("⛔ در حال حاضر بخش امانت فیزیکی کتابخانه به صلاحدید شورا موقتاً بسته میباشد.", show_alert=True)
    await callback.message.answer("⛔ در حال حاضر بخش امانت فیزیکی کتابخانه به صلاحدید شورا موقتاً بسته میباشد.")

@router.callback_query(F.data == "book_loan_disabled")
async def cb_book_loan_disabled(callback: CallbackQuery):
    await callback.answer("⛔ امکان امانت فیزیکی برای این کتاب در حال حاضر غیرفعال است (نسخه مرجع یا تحت تعمیر).", show_alert=True)
    await callback.message.answer("⛔ امکان امانت فیزیکی برای این کتاب در حال حاضر غیرفعال است (نسخه مرجع یا تحت تعمیر).")

@router.callback_query(F.data.startswith("book_reserve:"))
async def cb_book_reserve_start(callback: CallbackQuery, bot: Bot):
    """ثبت مستقیم رزرو فیزیکی کتاب با سیستم فریز ۷۲ ساعته بدون نیاز به زمان‌بندی دستی دانشجو"""
    await callback.answer()
    book_id = int(callback.data.split(":")[1])
    user_id = callback.from_user.id
    now = datetime.now(timezone.utc)
    freeze_deadline = now + timedelta(hours=72)

    async with async_session_factory() as session:
        # First check: If global library borrowing is disabled
        if not await is_global_borrowing_enabled(session):
            await callback.message.answer("⛔ در حال حاضر بخش امانت فیزیکی کتابخانه به صلاحدید شورا موقتاً بسته میباشد.")
            return

        # Fetch book
        b_stmt = select(Book).where(Book.id == book_id)
        b_res = await session.execute(b_stmt)
        book = b_res.scalars().first()

        if not book:
            await callback.message.answer("کتاب یافت نشد!")
            return

        # Second check: If not book.is_borrowable
        if not book.is_borrowable:
            await callback.message.answer("⛔ امکان امانت فیزیکی برای این کتاب در حال حاضر غیرفعال است (نسخه مرجع یا تحت تعمیر).")
            return

        # Check availability
        if not book.is_available:
            await callback.message.answer("متأسفانه موجودی این کتاب به اتمام رسیده است.")
            return

        # 1. Check user unreturned book restriction
        u_stmt = select(User).where(User.id == user_id)
        u_res = await session.execute(u_stmt)
        user = u_res.scalars().first()

        if user and user.has_unreturned_book:
            await callback.message.answer("⛔️ شما از ترم قبل کتاب عودت‌داده‌نشده دارید و امکان رزرو کتاب جدید ندارید!")
            return

        # 2. Check if student already has active reservation on this book
        l_stmt = select(BookLoan).where(
            BookLoan.user_id == user_id,
            BookLoan.book_id == book_id,
            BookLoan.status.in_(["frozen", "borrowed"])
        )
        l_res = await session.execute(l_stmt)
        active_loan = l_res.scalars().first()
        if active_loan:
            await callback.message.answer("⚠️ شما در حال حاضر این کتاب را در وضعیت رزرو یا امانت فعال دارید.")
            return

        # Decrement stock and create loan record with 72-hour freeze
        book.available_quantity -= 1
        loan = BookLoan(
            book_id=book.id,
            user_id=user_id,
            loan_type="physical",
            status="frozen",
            reserved_at=now,
            freeze_expires_at=freeze_deadline,
            pickup_date="ساعات اداری شورا (شنبه‌ها و سه‌شنبه‌ها ۱۲ الی ۱۳)",
            is_settled=False
        )
        session.add(loan)
        await session.commit()

    confirm_text = (
        "✅ **کتاب با موفقیت به نام شما فریز (رزرو) شد!**\n\n"
        f"📖 **عنوان کتاب:** {book.title}\n"
        f"✍️ **نویسنده:** {book.author}\n"
        f"⏳ **مهلت فریز ۷۲ ساعته:** تا ۳ روز آینده\n"
        "🕒 **برنامه تحویل حضوری:** شنبه‌ها و سه‌شنبه‌ها ساعت ۱۲ الی ۱۳\n"
        "📍 **محل تحویل:** دفتر شورای صنفی دانشکده مهندسی پزشکی\n\n"
        "⚠️ توجه: در صورت عدم مراجعه ظرف ۷۲ ساعت، رزرو لغو شده و کتاب در دسترس سایر دانشجویان قرار می‌گیرد."
    )
    await callback.message.edit_text(
        confirm_text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📋 فهرست کتاب‌های امانت من", callback_data="lib_my_loans")],
            [InlineKeyboardButton(text="🔙 بازگشت به فهرست دسته‌ها", callback_data="lib_back_to_cats")]
        ]),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data == "lib_my_loans")
async def cb_my_loans(callback: CallbackQuery):
    """مشاهده امانات فعال کاربر"""
    user_id = callback.from_user.id
    async with async_session_factory() as session:
        stmt = (
            select(BookLoan, Book)
            .join(Book, BookLoan.book_id == Book.id)
            .where(
                BookLoan.user_id == user_id,
                BookLoan.status.in_(["frozen", "borrowed"])
            )
        )
        res = await session.execute(stmt)
        loans = res.all()

    if not loans:
        await callback.answer("شما هیچ امانت یا رزرو فعالی در کتابخانه ندارید.", show_alert=True)
        return

    text = "📋 **فهرست کتب فریز شده یا در امانت شما:**\n\n"
    status_map = {
        "frozen": "⏳ در انتظار تحویل حضوری (فریز ۷۲ ساعته)",
        "borrowed": "📖 در دست امانت فیزیکی"
    }
    for loan, book in loans:
        text += (
            f"▫️ **کتاب:** {book.title}\n"
            f"   وضعیت: {status_map.get(loan.status, loan.status)}\n"
            f"   تاریخ ثبت: {loan.reserved_at.strftime('%Y/%m/%d') if loan.reserved_at else '-'}\n"
            f"   مراجعه تعیین‌شده: {loan.pickup_date or '-'}\n\n"
        )

    await callback.message.edit_text(text, reply_markup=get_library_categories_keyboard(), parse_mode="Markdown")
    await callback.answer()
