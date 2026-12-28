"""
Authentication and Student Onboarding Handler.
Handles /start, name, student ID, card photo upload, and admin approval/rejection.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select
from database.db import async_session_factory
from database.models import User
from keyboards.keyboards import (
    get_main_menu_keyboard,
    get_admin_verification_inline_keyboard,
    get_cancel_reply_keyboard
)
from handlers.lockers import sync_user_with_preexisting_lockers
from config import settings

router = Router()

class RegistrationStates(StatesGroup):
    waiting_for_full_name = State()
    waiting_for_student_id = State()
    waiting_for_card_photo = State()

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    """فرمان شروع ربات و بررسی وضعیت ثبت‌نام دانشجو"""
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name or ""

    async with async_session_factory() as session:
        stmt = select(User).where(User.id == user_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        is_admin_user = settings.is_any_admin(user_id) or (user and user.is_admin)

        if (user and user.is_verified) or is_admin_user:
            # Student is already verified
            await state.clear()
            pre_msg = ""
            if user and user.student_id:
                pre_locker = await sync_user_with_preexisting_lockers(session, user.id, user.student_id)
                if pre_locker:
                    pre_msg = f"\n\n🚪 **توجه:** با بررسی سوابق، کمد شماره **{pre_locker.locker_number}** (طبقه {pre_locker.floor}) به حساب کاربری شما متصل است."
            await message.answer(
                f"سلام {user.full_name or first_name} عزیز! 🌸\n\n"
                "به سامانه جامع خدمات دانشجویی **شورای صنفی دانشکده مهندسی پزشکی** خوش آمدید.\n"
                f"از منوی زیر می‌توانید بخش مورد نظر خود را انتخاب نمایید:{pre_msg}",
                reply_markup=get_main_menu_keyboard(is_admin=is_admin_user),
                parse_mode="Markdown"
            )
            return

        if user and user.status == "pending":
            await message.answer(
                "⏳ **مدارک شما در دست بررسی شورای صنفی است.**\n\n"
                "اطلاعات و تصویر کارت دانشجویی شما قبلاً ثبت شده و در نوبت تأیید توسط اعضای شورا قرار دارد.\n"
                "به محض تأیید نهایی، پیام فعال‌سازی دسترسی‌ها برای شما ارسال خواهد شد.",
                parse_mode="Markdown"
            )
            return

        # Start onboarding for new or rejected users
        welcome_text = (
            "سلام، به ربات رسمی **شورای صنفی دانشکده مهندسی پزشکی** خوش آمدید! 🩺🔬\n\n"
            "برای استفاده از امکانات (کتابخانه، کمدها، جزوات اساتید و...) احراز هویت دانشجویی الزامی است.\n\n"
            "لطفاً **نام و نام خانوادگی کامل** خود را به فارسی ارسال فرمایید:"
        )
        await state.set_state(RegistrationStates.waiting_for_full_name)
        await message.answer(welcome_text, reply_markup=get_cancel_reply_keyboard(), parse_mode="Markdown")

@router.message(RegistrationStates.waiting_for_full_name, F.text)
async def process_full_name(message: Message, state: FSMContext):
    """دریافت نام کامل دانشجو"""
    text = message.text.strip()
    if text == "❌ انصراف و بازگشت":
        await state.clear()
        await message.answer("فرآیند ثبت‌نام لغو شد. هر زمان آماده بودید دستور /start را ارسال فرمایید.")
        return

    if len(text) < 4:
        await message.answer("لطفاً نام و نام خانوادگی معتبر خود را وارد نمایید:")
        return

    await state.update_data(full_name=text)
    await state.set_state(RegistrationStates.waiting_for_student_id)
    await message.answer(
        f"متشکرم {text} گرامی.\n\n"
        "اکنون لطفاً **شماره دانشجویی** خود را به صورت عدد انگلیسی یا فارسی ارسال نمایید:"
    )

def normalize_digits(text: str) -> str:
    persian_digits = "۰۱۲۳۴۵۶۷۸۹"
    arabic_digits = "٠١٢٣٤٥٦٧٨٩"
    english_digits = "0123456789"
    translation_table = str.maketrans(persian_digits + arabic_digits, english_digits * 2)
    return text.strip().translate(translation_table)

@router.message(RegistrationStates.waiting_for_student_id, F.text)
async def process_student_id(message: Message, state: FSMContext):
    """دریافت شماره دانشجویی دانشجو"""
    raw_text = message.text.strip()
    if raw_text == "❌ انصراف و بازگشت":
        await state.clear()
        await message.answer("فرآیند ثبت‌نام لغو شد.")
        return

    student_id = normalize_digits(raw_text).replace(" ", "")

    # Validate according to Biomedical Engineering rules:
    # 1. contains only digits
    # 2. exact length 8 (3 digits entrance year + 2 digits '33' + 3 digits student code)
    # 3. faculty code: digits 4 and 5 (index 3:5) must be '33'
    if not student_id.isdigit() or len(student_id) != 8 or student_id[3:5] != "33":
        error_msg = (
            "❌ شماره دانشجویی وارد شده نامعتبر است!\n\n"
            "⚠️ نکات مهم:\n"
            "۱. شماره دانشجویی باید دقیقاً ۸ رقم باشد.\n"
            "۲. این بات مختص دانشجویان دانشکده مهندسی پزشکی است (رقم‌های ۴ و ۵ باید ۳۳ باشند).\n\n"
            "📌 مثال معتبر: 40133000\n\n"
            "لطفاً مجدداً شماره دانشجویی صحیح خود را وارد کنید:"
        )
        await message.answer(error_msg)
        return

    # Check if student ID already registered by another user
    async with async_session_factory() as session:
        stmt = select(User).where(User.student_id == student_id, User.id != message.from_user.id)
        res = await session.execute(stmt)
        existing = res.scalars().first()
        if existing:
            await message.answer(
                "⚠️ این شماره دانشجویی قبلاً در سیستم ثبت شده است!\n"
                "در صورت وجود مغایرت یا بروز مشکل، لطفاً با ادمین شورا تماس بگیرید."
            )
            return

    await state.update_data(student_id=student_id)
    await state.set_state(RegistrationStates.waiting_for_card_photo)
    await message.answer(
        "📷 در این مرحله لطفاً **تصویر کارت دانشجویی** یا **تصویر صفحه اول پرتال آموزشی (گلستان/سامانه آموزشی)** خود را ارسال فرمایید:\n\n"
        "💡 تصویر باید واضح، خوانا و بدون بازتاب نور شدید باشد."
    )

@router.message(RegistrationStates.waiting_for_card_photo, F.photo)
async def process_card_photo(message: Message, state: FSMContext, bot: Bot):
    """دریافت تصویر کارت دانشجویی و ارسال به ادمین شورا"""
    data = await state.get_data()
    full_name = data.get("full_name")
    student_id = data.get("student_id")
    photo_file_id = message.photo[-1].file_id
    user_id = message.from_user.id
    username = message.from_user.username

    # Save to database
    async with async_session_factory() as session:
        stmt = select(User).where(User.id == user_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        is_head_admin = settings.is_head_admin(user_id)

        eyear = student_id[:3] if student_id and len(student_id) >= 3 else ""

        if not user:
            user = User(
                id=user_id,
                username=username,
                full_name=full_name,
                student_id=student_id,
                entrance_year=eyear,
                card_photo_file_id=photo_file_id,
                is_verified=is_head_admin,
                status="approved" if is_head_admin else "pending",
                is_admin=is_head_admin
            )
            session.add(user)
        else:
            user.username = username
            user.full_name = full_name
            user.student_id = student_id
            user.entrance_year = eyear
            user.card_photo_file_id = photo_file_id
            user.status = "approved" if is_head_admin else "pending"
            user.is_verified = is_head_admin

        await session.commit()

    await state.clear()

    if is_head_admin:
        await message.answer(
            "👑 مدیر ارشد شورا شناسایی شد. دسترسی کامل به پنل شورا فعال است.",
            reply_markup=get_main_menu_keyboard(is_admin=True)
        )
        return

    # Notify student
    await message.answer(
        "✅ **اطلاعات و مدرک شما با موفقیت ثبت شد.**\n\n"
        "درخواست عضویت شما به مسئولین شورای صنفی ارسال گردید. پس از بررسی مدارک، دسترسی شما فعال شده و از طریق همین ربات به شما پیام داده خواهد شد. از شکیبایی شما سپاسگزاریم. 🌸",
        parse_mode="Markdown"
    )

    # Notify Head Admin
    admin_caption = (
        "📋 **درخواست احراز هویت دانشجو جدید**\n\n"
        f"👤 **نام و نام خانوادگی:** {full_name}\n"
        f"🎓 **شماره دانشجویی:** `{student_id}`\n"
        f"🆔 **شناسه تلگرام:** `{user_id}`\n"
        f"🌐 **نام کاربری:** @{username or 'ندارد'}\n\n"
        "لطفاً با مشاهده مدرک ارسالی، وضعیت را تعیین فرمایید:"
    )
    for target_admin_id in settings.admin_id_list:
        try:
            await bot.send_photo(
                chat_id=target_admin_id,
                photo=photo_file_id,
                caption=admin_caption,
                reply_markup=get_admin_verification_inline_keyboard(user_id),
                parse_mode="Markdown"
            )
        except Exception as e:
            print(f"Error notifying admin: {e}")

@router.callback_query(F.data.startswith("verify_accept:"))
async def cb_verify_accept(callback: CallbackQuery, bot: Bot):
    """تأیید مدارک دانشجو توسط ادمین"""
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

    # Edit admin message
    await callback.message.edit_caption(
        caption=f"{callback.message.caption}\n\n✅ **وضعیت:** توسط شورای صنفی تأیید شد.",
        parse_mode="Markdown"
    )
    await callback.answer("دانشجو با موفقیت تأیید شد.")

    # Send welcome to student
    try:
        welcome_text = (
            "🎉 **تبریک! مدرک و هویت دانشجویی شما تأیید گردید.**\n\n"
            "اکنون دسترسی شما به تمامی خدمات شورای صنفی شامل امانت کتاب، ثبت‌نام کمد و دریافت جزوات فعال است.\n"
            "لطفاً از صفحه کلید زیر استفاده فرمایید:"
        )
        if pre_locker:
            welcome_text += (
                f"\n\n🚪 **توجه:** با بررسی سوابق، کمد شماره **{pre_locker.locker_number}** (طبقه {pre_locker.floor}) که قبلاً تحویل گرفته بودید به حساب تلگرام شما متصل شد."
            )
        await bot.send_message(
            chat_id=target_user_id,
            text=welcome_text,
            reply_markup=get_main_menu_keyboard(is_admin=False),
            parse_mode="Markdown"
        )
    except Exception as e:
        print(f"Error messaging accepted student: {e}")

@router.callback_query(F.data.startswith("verify_reject:"))
async def cb_verify_reject(callback: CallbackQuery, bot: Bot):
    """رد مدرک دانشجو توسط ادمین"""
    target_user_id = int(callback.data.split(":")[1])

    async with async_session_factory() as session:
        stmt = select(User).where(User.id == target_user_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        if user:
            user.is_verified = False
            user.status = "rejected"
            await session.commit()

    await callback.message.edit_caption(
        caption=f"{callback.message.caption}\n\n❌ **وضعیت:** مدارک این دانشجو رد شد.",
        parse_mode="Markdown"
    )
    await callback.answer("مدرک دانشجو رد شد.")

    try:
        await bot.send_message(
            chat_id=target_user_id,
            text=(
                "❌ **اطلاعیه شورای صنفی دانشکده مهندسی پزشکی**\n\n"
                "دانشجوی گرامی، متأسفانه مدرک ارسالی شما (تصویر کارت دانشجویی یا پرتال) خوانا نبوده یا با مشخصات مطابقت نداشت و مورد تأیید قرار نگرفت.\n\n"
                "لطفاً با ارسال مجدد دستور /start مدارک واضح‌تر و دقیق‌تری بارگذاری فرمایید."
            ),
            parse_mode="Markdown"
        )
    except Exception as e:
        print(f"Error messaging rejected student: {e}")

@router.message(F.text == "👤 وضعیت من و مدارک")
async def show_my_status(message: Message):
    """نمایش مشخصات و وضعیت امانات دانشجو"""
    user_id = message.from_user.id
    async with async_session_factory() as session:
        stmt = select(User).where(User.id == user_id)
        res = await session.execute(stmt)
        user = res.scalars().first()

        if not user or not user.is_verified:
            await message.answer("شما هنوز احراز هویت نشده‌اید. لطفاً /start را بزنید.")
            return

        status_text = (
            "👤 **اطلاعات کاربری و وضعیت تحصیلی:**\n\n"
            f"▫️ **نام:** {user.full_name}\n"
            f"▫️ **شماره دانشجویی:** `{user.student_id}`\n"
            f"▫️ **وضعیت عضویت:** {'✅ تأیید شده' if user.is_verified else 'در انتظار'}\n"
            f"▫️ **وضعیت بدهی کتاب:** {'⚠️ بدهکار کتاب عودت‌داده‌نشده' if user.has_unreturned_book else '✅ بدون بدهی'}\n"
        )
        await message.answer(status_text, parse_mode="Markdown")

@router.message(F.text == "📞 ارتباط با شورای صنفی")
async def show_contact_info(message: Message):
    """اطلاعات تماس با شورای صنفی"""
    contact_text = (
        "🏛 **شورای صنفی دانشجویان دانشکده مهندسی پزشکی**\n\n"
        "جهت پیگیری امور، ارائه پیشنهادات و انتقادات، یا رفع مشکلات می‌توانید از راه‌های زیر با ما در ارتباط باشید:\n\n"
        "📍 **دفتر شورا:** دانشکده مهندسی پزشکی، طبقه همکف، اتاق شورای صنفی\n"
        "📩 **آیدی دبیر و مسئولین شورا:** @bme_council_admin\n"
        "📢 **کانال اطلاع‌رسانی:** @bme_council_channel\n\n"
        "همواره پاسخگوی شما عزیزان هستیم. 🌸"
    )
    await message.answer(contact_text, parse_mode="Markdown")
