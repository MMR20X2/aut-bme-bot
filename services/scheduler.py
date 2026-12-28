"""
Scheduler service for 72-hour freeze expiration and 48-hour unverified user purge.
Cancels expired physical book reservations, restores inventory, and alerts students.
Purges pending user registrations older than 48 hours.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from datetime import datetime, timedelta, timezone
import logging
from sqlalchemy import select
from database.db import async_session_factory
from database.models import BookLoan, Book, User

logger = logging.getLogger(__name__)

async def cancel_expired_freezes(bot) -> int:
    """
    Checks for all physical book reservations whose 72-hour freeze period has expired.
    Restores book stock, marks loan as expired_cancelled, and notifies the student.
    Returns the count of cancelled loans.
    """
    now = datetime.now(timezone.utc)
    cancelled_count = 0

    async with async_session_factory() as session:
        # Find all loans in 'frozen' status whose freeze_expires_at has passed
        stmt = (
            select(BookLoan, Book, User)
            .join(Book, BookLoan.book_id == Book.id)
            .join(User, BookLoan.user_id == User.id)
            .where(
                BookLoan.status == "frozen",
                BookLoan.freeze_expires_at <= now
            )
        )
        result = await session.execute(stmt)
        expired_records = result.all()

        for loan, book, user in expired_records:
            loan.status = "expired_cancelled"
            book.available_quantity += 1
            cancelled_count += 1

            # Send Persian notification to student
            message_text = (
                "⚠️ **اطلاعیه لغو خودکار رزرو کتاب**\n\n"
                f"دانشجوی گرامی {user.full_name or ''}،\n"
                f"مهلت ۷۲ ساعته فریز و تحویل حضوری کتاب زیر به پایان رسید و رزرو شما به صورت خودکار لغو گردید:\n\n"
                f"📖 **عنوان کتاب:** {book.title}\n"
                f"✍️ **نویسنده:** {book.author}\n"
                f"📚 **درس:** {book.course_name}\n\n"
                "🔄 موجودی کتاب به سیستم بازگردانده شد. در صورت تمایل می‌توانید در زمان مناسب مجدداً برای رزرو اقدام فرمایید."
            )
            try:
                await bot.send_message(chat_id=user.id, text=message_text, parse_mode="Markdown")
            except Exception as e:
                logger.error(f"Failed to send freeze cancellation notice to user {user.id}: {e}")

        await session.commit()

    if cancelled_count > 0:
        logger.info(f"Processed {cancelled_count} expired book reservations.")
    return cancelled_count

async def purge_expired_pending_users(bot) -> int:
    """
    Checks for users where is_verified == False and created_at <= NOW() - 48 hours.
    Sends a polite notice and deletes/resets their unverified record so they can register again.
    Returns the count of purged users.
    """
    now = datetime.now(timezone.utc)
    two_days_ago = now - timedelta(hours=48)
    purged_count = 0

    async with async_session_factory() as session:
        stmt = select(User).where(
            User.is_verified == False,
            User.created_at <= two_days_ago
        )
        result = await session.execute(stmt)
        expired_users = result.scalars().all()

        for user in expired_users:
            purged_count += 1
            user_chat_id = user.id
            notice_text = (
                "⏳ **اطلاعیه انقضای مهلت بررسی مدارک**\n\n"
                "دانشجوی گرامی،\n"
                "مهلت بررسی مدارک هویتی شما پس از ۴۸ ساعت منقضی گردید.\n"
                "جهت فعال‌سازی دسترسی‌های دانشجویی، لطفاً مجدداً با ارسال دستور /start مشخصات و تصویر کارت دانشجویی خود را ثبت نمایید. 🌸"
            )
            try:
                await bot.send_message(chat_id=user_chat_id, text=notice_text, parse_mode="Markdown")
            except Exception as e:
                logger.warning(f"Could not notify expired unverified user {user_chat_id}: {e}")

            # Delete the unverified record so they can onboard cleanly with their student ID
            await session.delete(user)

        await session.commit()

    if purged_count > 0:
        logger.info(f"Purged {purged_count} expired unverified pending users.")
    return purged_count

