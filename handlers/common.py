"""
Global Common Handlers.
Provides universal back/cancel handling across any FSM state,
and unified quick search for books and professors/pamphlets.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import StateFilter, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, or_
from database.db import async_session_factory
from database.models import User, Book, Pamphlet
from keyboards.keyboards import get_main_menu_keyboard, get_cancel_reply_keyboard
from config import settings

router = Router()

class UnifiedSearchStates(StatesGroup):
    waiting_for_search_query = State()

CANCEL_TEXTS = [
    "🔙 بازگشت",
    "❌ انصراف و بازگشت",
    "🔙 انصراف",
    "🔙 بازگشت به منوی اصلی",
    "انصراف",
    "بازگشت",
    "/cancel"
]

@router.message(StateFilter("*"), F.text.in_(CANCEL_TEXTS))
async def global_cancel_handler(message: Message, state: FSMContext):
    """
    هندلر سراسری انصراف و بازگشت با اولویت بالا.
    در هر وضعیتی (FSM State) باشد، وضعیت را فوراً پاک کرده و منوی متناسب را نمایش می‌دهد.
    """
    await state.clear()
    user_id = message.from_user.id
    is_admin = settings.is_any_admin(user_id)
    await message.answer(
        "عملیات جاری لغو شد و به منوی اصلی بازگشتید. 🌸",
        reply_markup=get_main_menu_keyboard(is_admin=is_admin)
    )

@router.callback_query(StateFilter("*"), F.data.in_(["back_to_menu", "admin_close", "lib_home", "prof_home"]))
async def global_callback_cancel_handler(callback: CallbackQuery, state: FSMContext):
    """هندلر سراسری بازگشت اینلاین"""
    await state.clear()
    user_id = callback.from_user.id
    is_admin = settings.is_any_admin(user_id)
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer(
        "به منوی اصلی بازگشتید. 🌸",
        reply_markup=get_main_menu_keyboard(is_admin=is_admin)
    )
    await callback.answer()

# =========================================================================
# Feature 5: Unified Direct Search (جستجوی سریع کتاب یا استاد)
# =========================================================================

@router.message(F.text == "🔍 جستجوی سریع (کتاب یا استاد)")
@router.message(Command("search"))
async def start_quick_search(message: Message, state: FSMContext):
    """شروع فرآیند جستجوی جامع مستقیم کتب و اساتید"""
    user_id = message.from_user.id
    async with async_session_factory() as session:
        u_stmt = select(User).where(User.id == user_id)
        u_res = await session.execute(u_stmt)
        user = u_res.scalars().first()

        is_admin = settings.is_head_admin(user_id) or (user and user.is_admin)
        if not is_admin and (not user or not user.is_verified):
            await message.answer("⚠️ برای استفاده از قابلیت جستجو، لطفاً ابتدا با ارسال دستور /start احراز هویت نمایید.")
            return

    await state.set_state(UnifiedSearchStates.waiting_for_search_query)
    prompt = (
        "🔍 **جستجوی مستقیم در بانک کتاب‌ها، دروس و اساتید**\n\n"
        "لطفاً عنوان کتاب، نام نویسنده، نام درس یا نام استاد مورد نظر را وارد نمایید:\n"
        "_(مثال: بیومکانیک، ریاضی ۱، دکتر توحیدخواه، گایتون)_"
    )
    await message.answer(prompt, reply_markup=get_cancel_reply_keyboard(), parse_mode="Markdown")

@router.message(UnifiedSearchStates.waiting_for_search_query, F.text)
async def process_quick_search(message: Message, state: FSMContext):
    """پردازش متن جستجو در جداول کتب و جزوات اساتید"""
    query_text = message.text.strip()
    if query_text in CANCEL_TEXTS:
        await state.clear()
        is_admin = settings.is_head_admin(message.from_user.id)
        await message.answer("جستجو لغو شد.", reply_markup=get_main_menu_keyboard(is_admin=is_admin))
        return

    q = f"%{query_text}%"
    async with async_session_factory() as session:
        # Search books
        b_stmt = select(Book).where(
            or_(
                Book.title.ilike(q),
                Book.author.ilike(q),
                Book.course_name.ilike(q)
            )
        ).limit(8)
        b_res = await session.execute(b_stmt)
        books = b_res.scalars().all()

        # Search pamphlets
        p_stmt = select(Pamphlet).where(
            or_(
                Pamphlet.professor_name.ilike(q),
                Pamphlet.course_name.ilike(q),
                Pamphlet.title.ilike(q)
            )
        ).limit(8)
        p_res = await session.execute(p_stmt)
        pamphlets = p_res.scalars().all()

    await state.clear()
    is_admin = settings.is_head_admin(message.from_user.id)

    if not books and not pamphlets:
        await message.answer(
            f"❌ متأسفانه نتیجه‌ای برای «**{query_text}**» در بانک کتب و جزوات شورا یافت نشد.\n"
            "لطفاً عبارت دیگری را جستجو کرده یا املای کلمات را بررسی فرمایید.",
            reply_markup=get_main_menu_keyboard(is_admin=is_admin),
            parse_mode="Markdown"
        )
        return

    response_lines = [f"🔍 **نتایج جستجو برای:** «{query_text}»\n"]
    inline_buttons = []

    if books:
        response_lines.append("📚 **کتاب‌های منطبق:**")
        for b in books:
            phys_status = f"🟢 موجود فیزیکی ({b.available_quantity} جلد)" if b.available_quantity > 0 else "🟡 در دست امانت"
            dig_status = "✅ نسخه دیجیتال دارد" if b.has_digital else "❌ بدون PDF"
            response_lines.append(f"▫️ **{b.title}** ({b.author}) - درس {b.course_name}\n   وضعیت: {phys_status} | {dig_status}")
            
            row = [InlineKeyboardButton(text=f"📖 رزرو/مشاهده {b.title[:18]}", callback_data=f"book_view:{b.id}")]
            if b.has_digital:
                row.append(InlineKeyboardButton(text="📥 دانلود PDF", callback_data=f"book_dl:{b.id}"))
            inline_buttons.append(row)
        response_lines.append("")

    if pamphlets:
        response_lines.append("📑 **جزوات و منابع اساتید:**")
        for p in pamphlets:
            response_lines.append(f"▫️ **{p.title}** - درس {p.course_name} (استاد {p.professor_name})")
            inline_buttons.append([
                InlineKeyboardButton(
                    text=f"📥 دریافت جزوه {p.title[:22]} (استاد {p.professor_name})",
                    callback_data=f"pamphlet_get:{p.id}"
                )
            ])

    reply_markup = InlineKeyboardMarkup(inline_keyboard=inline_buttons) if inline_buttons else None
    await message.answer(
        "\n".join(response_lines),
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )
    # Also restore main keyboard
    await message.answer(
        "برای انتخاب عملیات بعدی می‌توانید از منوی زیر استفاده فرمایید:",
        reply_markup=get_main_menu_keyboard(is_admin=is_admin)
    )

