import os
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from sqlalchemy import select, or_
from database.db import async_session_factory
from database.models import User, Locker
from handlers.lockers import sync_user_with_preexisting_lockers, normalize_student_id

async def sync_existing_owners():
    print("🔄 در حال شروع بررسی و همگام‌سازی دارندگان کمد با حساب‌های کاربری ربات...")
    synced_count = 0

    async with async_session_factory() as session:
        # Query all verified users with a student_id
        stmt = select(User).where(User.student_id.is_not(None), User.is_verified == True)
        res = await session.execute(stmt)
        users = res.scalars().all()
        print(f"👥 تعداد کل دانشجویان تأیید شده: {len(users)} نفر")

        for user in users:
            sid = normalize_student_id(user.student_id)
            if not sid:
                continue

            # Check if user is already linked to a locker
            stmt_already = select(Locker).where(
                or_(
                    Locker.allocated_user_id == user.id,
                    Locker.allocated_partner_user_id == user.id
                )
            )
            already_linked = (await session.execute(stmt_already)).scalars().first()
            if already_linked:
                # Already linked
                continue

            # Attempt to find and link preexisting locker
            locker = await sync_user_with_preexisting_lockers(session, user.id, sid)
            if locker:
                synced_count += 1
                owner_role = "اصلی" if locker.allocated_user_id == user.id else "هم‌گروهی"
                print(f"✅ دانشجو {user.full_name} ({user.student_id}) -> کمد شماره {locker.locker_number} (طبقه {locker.floor}) به عنوان دارنده {owner_role} متصل شد.")

    print(f"\n✨ Successfully synced {synced_count} existing locker owners with their Telegram accounts.")

if __name__ == "__main__":
    asyncio.run(sync_existing_owners())
