import asyncio
import os
import sys

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from sqlalchemy import select, or_, and_, func
from database.db import async_session_factory
from database.models import Locker, LockerApplication

async def fix_allocated_lockers_status():
    async with async_session_factory() as session:
        # 1. Find lockers with owners that are incorrectly marked as 'available'
        stmt = select(Locker).where(
            Locker.status == "available",
            or_(
                Locker.allocated_user_id.is_not(None),
                Locker.allocated_partner_user_id.is_not(None),
                and_(
                    Locker.current_owner_info.is_not(None),
                    func.trim(Locker.current_owner_info) != "",
                    Locker.current_owner_info != "-"
                )
            )
        )
        res = await session.execute(stmt)
        lockers_to_fix = res.scalars().all()

        updated_count = 0
        print(f"🔍 Found {len(lockers_to_fix)} lockers with owner info currently marked as 'available'.")

        for locker in lockers_to_fix:
            old_status = locker.status
            locker.status = "allocated"
            locker.is_in_lottery = False
            updated_count += 1
            print(f"  - Locker {locker.locker_number}: status {old_status} -> allocated, is_in_lottery -> False | Owner: {locker.current_owner_info}")

        # 2. Also check if any lockers are active in LockerApplication but marked 'available'
        active_app_stmt = select(LockerApplication).where(
            LockerApplication.allocated_locker_id.is_not(None),
            LockerApplication.status.in_([
                'winner', 'winner_pending_payment', 'payment_pending',
                'payment_submitted', 'allocated', 'key_delivered'
            ])
        )
        apps_res = await session.execute(active_app_stmt)
        active_apps = apps_res.scalars().all()

        reserved_count = 0
        for app in active_apps:
            lk = (await session.execute(select(Locker).where(Locker.id == app.allocated_locker_id))).scalars().first()
            if lk and lk.status == "available":
                new_status = "allocated" if app.status in ["allocated", "key_delivered"] else "reserved"
                lk.status = new_status
                lk.is_in_lottery = False
                if not lk.allocated_user_id:
                    lk.allocated_user_id = app.user_id_1
                if not lk.allocated_partner_user_id and app.user_id_2:
                    lk.allocated_partner_user_id = app.user_id_2
                reserved_count += 1
                print(f"  - Locker {lk.locker_number} (from App {app.id}): status available -> {new_status}, is_in_lottery -> False")

        await session.commit()
        total_corrected = updated_count + reserved_count
        print(f"\n✅ Total corrected lockers: {total_corrected} ({updated_count} owner-based, {reserved_count} app-based).")
        return total_corrected

if __name__ == "__main__":
    asyncio.run(fix_allocated_lockers_status())
