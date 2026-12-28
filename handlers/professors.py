"""
Professors and Pamphlets Handler with Telegram Private Channel as Unlimited Free Cloud Storage.
Browsing: Professor Name -> Course Pamphlets -> Direct copy_message delivery.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, Document
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func
from database.db import async_session_factory
from database.models import User, Pamphlet
from keyboards.keyboards import (
    get_professors_list_keyboard,
    get_pamphlets_list_keyboard,
    get_cancel_reply_keyboard,
    get_main_menu_keyboard
)
from config import settings

router = Router()

class AdminAddPamphletStates(StatesGroup):
    waiting_for_professor_name = State()
    waiting_for_course_name = State()
    waiting_for_title = State()
    waiting_for_document = State()

# =========================================================================
# Student Browse & Download Flow
# =========================================================================

@router.message(F.text == "👨‍🏫 کتب و جزوات اساتید")
async def show_professors_menu(message: Message):
    """نمایش لیست اساتید دارای جزوه و منبع"""
    user_id = message.from_user.id

    async with async_session_factory() as session:
        u_stmt = select(User).where(User.id == user_id)
        u_res = await session.execute(u_stmt)
        user = u_res.scalars().first()

        if not user or not user.is_verified:
            await message.answer("⚠️ لطفاً ابتدا با ارسال دستور /start احراز هویت فرمایید.")
            return

        # Fetch distinct professor names
        stmt = select(Pamphlet.professor_name).distinct().order_by(Pamphlet.professor_name.asc())
        res = await session.execute(stmt)
        professors = res.scalars().all()

    if not professors:
        # Default professors of biomedical engineering faculty
        default_profs = [
            "دکتر توحیدخواه",
            "دکتر فیروزآبادی",
            "دکتر نجاریان",
            "دکتر شریفی",
            "دکتر فتح‌اله‌پور"
        ]
        text = (
            "👨‍🏫 **بانک جامع کتب و جزوات اساتید دانشکده مهندسی پزشکی**\n\n"
            "در این بخش می‌توانید جزوات کلاسی، اسلایدها و نمونه سوالات اساتید را دریافت فرمایید.\n\n"
            "هنوز فایلی ثبت نشده است. اساتید نمونه جهت بارگذاری:"
        )
        await message.answer(text, reply_markup=get_professors_list_keyboard(default_profs), parse_mode="Markdown")
        return

    text = (
        "👨‍🏫 **بانک جامع کتب و جزوات اساتید دانشکده مهندسی پزشکی**\n\n"
        "تمامی فایل‌ها به صورت مستقیم و بدون افت سرعت از مخزن ابری شورا ارسال می‌شوند.\n"
        "لطفاً استاد مورد نظر خود را انتخاب نمایید:"
    )
    await message.answer(text, reply_markup=get_professors_list_keyboard(professors), parse_mode="Markdown")

@router.callback_query(F.data == "prof_home")
async def cb_prof_home(callback: CallbackQuery):
    """خروج از منوی اساتید"""
    await callback.message.delete()
    await callback.answer()

@router.callback_query(F.data == "prof_back_to_list")
async def cb_prof_back(callback: CallbackQuery):
    """بازگشت به فهرست اساتید"""
    async with async_session_factory() as session:
        stmt = select(Pamphlet.professor_name).distinct().order_by(Pamphlet.professor_name.asc())
        res = await session.execute(stmt)
        professors = res.scalars().all()

    if not professors:
        professors = ["دکتر توحیدخواه", "دکتر فیروزآبادی", "دکتر نجاریان"]

    await callback.message.edit_text(
        "👨‍🏫 لطفاً استاد مورد نظر خود را انتخاب فرمایید:",
        reply_markup=get_professors_list_keyboard(professors)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("prof_view:"))
async def cb_view_professor_pamphlets(callback: CallbackQuery):
    """نمایش جزوات یک استاد خاص"""
    professor_name = callback.data.split(":")[1]

    async with async_session_factory() as session:
        stmt = select(Pamphlet).where(Pamphlet.professor_name == professor_name).order_by(Pamphlet.id.desc())
        res = await session.execute(stmt)
        pamphlets = res.scalars().all()

    if not pamphlets:
        await callback.answer(f"هنوز جزوه‌ای برای {professor_name} بارگذاری نشده است.", show_alert=True)
        return

    text = (
        f"👨‍🏫 **جزوات و منابع آموزشی {professor_name}**\n\n"
        "جهت دریافت رایگان فایل PDF، روی عنوان جزوه کلیک فرمایید:"
    )
    await callback.message.edit_text(
        text,
        reply_markup=get_pamphlets_list_keyboard(pamphlets),
        parse_mode="Markdown"
    )
    await callback.answer()

@router.callback_query(F.data.startswith("pamphlet_get:"))
async def cb_get_pamphlet(callback: CallbackQuery, bot: Bot):
    """
    تحویل مستقیم جزوه از کانال مخزن تلگرام با استفاده از copy_message
    بدون تگ فوروارد، بدون مصرف ترافیک و حافظه سرور ورسل.
    """
    pamphlet_id = int(callback.data.split(":")[1])
    user_id = callback.from_user.id

    async with async_session_factory() as session:
        stmt = select(Pamphlet).where(Pamphlet.id == pamphlet_id)
        res = await session.execute(stmt)
        pamphlet = res.scalars().first()

    if not pamphlet:
        await callback.answer("جزوه یافت نشد!", show_alert=True)
        return

    await callback.answer("در حال کپی و ارسال فایل از مخزن ابری...")

    # Method 1: copy_message from Private Storage Channel (Zero bandwidth consumption)
    try:
        await bot.copy_message(
            chat_id=user_id,
            from_chat_id=pamphlet.storage_channel_id,
            message_id=pamphlet.storage_message_id
        )
        return
    except Exception as e:
        print(f"copy_message failed: {e}. Falling back to send_document with file_id.")

    # Method 2: send_document using cached file_id
    try:
        await bot.send_document(
            chat_id=user_id,
            document=pamphlet.file_id,
            caption=(
                f"📄 **{pamphlet.title}**\n"
                f"👨‍🏫 استاد: {pamphlet.professor_name}\n"
                f"🎓 درس: {pamphlet.course_name}\n\n"
                "کانال مخزن شورای صنفی دانشکده مهندسی پزشکی 🩺"
            ),
            parse_mode="Markdown"
        )
    except Exception as ex:
        await callback.message.answer(f"خطا در ارسال فایل: {ex}")

# =========================================================================
# Admin Pamphlet Upload Flow
# =========================================================================

@router.callback_query(F.data == "admin_add_pamphlet")
async def cb_admin_add_pamphlet_start(callback: CallbackQuery, state: FSMContext):
    """شروع ثبت جزوه جدید توسط ادمین شورا"""
    if not settings.is_head_admin(callback.from_user.id):
        await callback.answer("شما دسترسی ادمین ندارید.", show_alert=True)
        return

    await state.set_state(AdminAddPamphletStates.waiting_for_professor_name)
    await callback.message.answer(
        "👨‍🏫 **مرحله ۱:** لطفاً **نام استاد** را وارد نمایید (مثال: دکتر فیروزآبادی):",
        reply_markup=get_cancel_reply_keyboard()
    )
    await callback.answer()

@router.message(AdminAddPamphletStates.waiting_for_professor_name, F.text)
async def process_pamphlet_prof_name(message: Message, state: FSMContext):
    if message.text == "❌ انصراف و بازگشت":
        await state.clear()
        await message.answer("لغو شد.", reply_markup=get_main_menu_keyboard(is_admin=True))
        return

    await state.update_data(professor_name=message.text.strip())
    await state.set_state(AdminAddPamphletStates.waiting_for_course_name)
    await message.answer("🎓 **مرحله ۲:** لطفاً **نام درس** مربوطه را وارد نمایید (مثال: پردازش سیگنال‌های زیستی):")

@router.message(AdminAddPamphletStates.waiting_for_course_name, F.text)
async def process_pamphlet_course_name(message: Message, state: FSMContext):
    if message.text == "❌ انصراف و بازگشت":
        await state.clear()
        await message.answer("لغو شد.", reply_markup=get_main_menu_keyboard(is_admin=True))
        return

    await state.update_data(course_name=message.text.strip())
    await state.set_state(AdminAddPamphletStates.waiting_for_title)
    await message.answer("📝 **مرحله ۳:** لطفاً **عنوان یا مبحث جزوه** را وارد نمایید (مثال: جزوه دست‌نویس کامل مبحث فیلترها):")

@router.message(AdminAddPamphletStates.waiting_for_title, F.text)
async def process_pamphlet_title(message: Message, state: FSMContext):
    if message.text == "❌ انصراف و بازگشت":
        await state.clear()
        await message.answer("لغو شد.", reply_markup=get_main_menu_keyboard(is_admin=True))
        return

    await state.update_data(title=message.text.strip())
    await state.set_state(AdminAddPamphletStates.waiting_for_document)
    await message.answer(
        "📎 **مرحله ۴:** اکنون فایل **PDF یا سند جزوه** را ارسال نمایید:\n"
        "(ربات فایل را به کانال مخزن ابری ارسال کرده و شناسه دائمی آن را ذخیره می‌کند)"
    )

@router.message(AdminAddPamphletStates.waiting_for_document, F.document)
async def process_pamphlet_document(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    doc: Document = message.document
    prof_name = data.get("professor_name")
    course_name = data.get("course_name")
    title = data.get("title")

    try:
        # Send document into the Storage Channel to obtain permanent channel message_id
        channel_caption = (
            f"📄 **{title}**\n"
            f"👨‍🏫 استاد: {prof_name}\n"
            f"🎓 درس: {course_name}\n"
            "مخزن فایل‌های شورای صنفی دانشکده مهندسی پزشکی 🩺"
        )

        storage_msg = None
        try:
            storage_msg = await bot.send_document(
                chat_id=settings.STORAGE_CHANNEL_ID,
                document=doc.file_id,
                caption=channel_caption,
                parse_mode="Markdown"
            )
        except Exception as e:
            print(f"Warning: Failed to post to storage channel: {e}. Using current message as reference.")

        channel_msg_id = storage_msg.message_id if storage_msg else message.message_id
        storage_cid = settings.STORAGE_CHANNEL_ID if storage_msg else message.chat.id

        async with async_session_factory() as session:
            pamphlet = Pamphlet(
                professor_name=prof_name,
                course_name=course_name,
                title=title,
                storage_channel_id=storage_cid,
                storage_message_id=channel_msg_id,
                file_id=doc.file_id,
                file_name=doc.file_name
            )
            session.add(pamphlet)
            await session.commit()

        await message.answer(
            "✅ **جزوه با موفقیت در مخزن ابری شورا ثبت گردید.**\n\n"
            f"▫️ استاد: {prof_name}\n"
            f"▫️ درس: {course_name}\n"
            f"▫️ عنوان: {title}\n"
            f"▫️ شناسه پیام در مخزن: `{channel_msg_id}`\n\n"
            "اکنون تمامی دانشجویان می‌توانند این جزوه را مستقیماً از بخش جزوات اساتید دریافت نمایند.",
            reply_markup=get_main_menu_keyboard(is_admin=True),
            parse_mode="Markdown"
        )
    except Exception as ex:
        print(f"Error registering pamphlet: {ex}")
        await message.answer(
            f"❌ **خطا در فرآیند ثبت جزوه:**\n{ex}\nلطفاً مجدداً اقدام فرمایید.",
            reply_markup=get_main_menu_keyboard(is_admin=True),
            parse_mode="Markdown"
        )
    finally:
        await state.clear()

@router.message(AdminAddPamphletStates.waiting_for_document)
async def process_pamphlet_invalid_type(message: Message):
    await message.answer(
        "⚠️ لطفاً فایل جزوه را به صورت **سند یا فایل PDF (Document)** ارسال نمایید.\n"
        "یا در صورت تمایل جهت لغو، «🔙 بازگشت» را لمس کنید."
    )
