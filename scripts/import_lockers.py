import os
import sys
import csv
import asyncio

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text, select
from database.db import engine, async_session_factory
from database.models import Locker

def clean_val(val: str) -> str:
    if not val:
        return ""
    v = str(val).strip()
    if v.endswith(".0"):
        v = v[:-2]
    return "" if v == "0" else v

async def import_lockers():
    print("=" * 60)
    print("🚀 آغاز اسکریپت واردسازی اطلاعات کمدها به Neon PostgreSQL...")
    print("=" * 60)

    # 1. Run ALTER TABLE to ensure current_owner_info exists
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE lockers ADD COLUMN IF NOT EXISTS current_owner_info VARCHAR(300);"))
        print("✅ ستون current_owner_info در جدول lockers بررسی و تأیید شد.")

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    csv_path = os.getenv("LOCKERS_CSV_PATH", os.path.join(base_dir, "lockers_data.csv"))

    if not os.path.exists(csv_path):
        print(f"❌ فایل CSV در مسیر {csv_path} یافت نشد!")
        return

    async with async_session_factory() as session:
        # Load all existing lockers into memory for fast lookup
        stmt = select(Locker)
        res = await session.execute(stmt)
        existing_lockers = {str(l.locker_number).strip(): l for l in res.scalars().all()}
        print(f"ℹ️ تعداد کمدهای موجود قبلی در دیتابیس: {len(existing_lockers)}")

        created_count = 0
        updated_count = 0

        floor1_total = 0
        floor1_allocated = 0
        floor1_available = 0

        floor2_total = 0

        # --- Process Floor 1 from CSV (1001-1212) ---
        print("\n📥 در حال پردازش کمدهای طبقه اول از فایل CSV...")
        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            first_col = reader.fieldnames[0] if reader.fieldnames else "F"

            for row in reader:
                num_raw = clean_val(row.get("F") or row.get(first_col) or "")
                if not num_raw.isdigit():
                    continue

                num = int(num_raw)
                if not (1001 <= num <= 1212):
                    continue

                locker_str = str(num)
                floor1_total += 1

                # Location calculation
                if 1001 <= num <= 1164:
                    location = "راهرو شمالی طبقه اول"
                else:
                    location = "راهرو جنوبی طبقه اول"

                # Previous owner info
                prev_name = clean_val(row.get("دارنده قبلی کمد"))
                prev_sid = clean_val(row.get("شماره دانشجویی2"))
                settle_date = clean_val(row.get("تاریخ تسویه"))

                prev_person = ""
                if prev_name and prev_sid:
                    prev_person = f"{prev_name} ({prev_sid})"
                elif prev_name:
                    prev_person = prev_name
                elif prev_sid:
                    prev_person = f"دانشجو ({prev_sid})"

                if prev_person and settle_date:
                    previous_owner_info = f"{prev_person} - {settle_date}"
                elif prev_person:
                    previous_owner_info = prev_person
                elif settle_date:
                    previous_owner_info = f"تسویه: {settle_date}"
                else:
                    previous_owner_info = None

                # Current owner info
                curr_name1 = clean_val(row.get("دارنده فعلی کمد"))
                curr_name2 = clean_val(row.get("دارنده دوم"))
                curr_sid1 = clean_val(row.get("شماره دانشجویی"))
                curr_sid2 = clean_val(row.get("شمارهع دانشجویی دوم") or row.get("شماره دانشجویی دوم"))

                p1 = ""
                if curr_name1 and curr_sid1:
                    p1 = f"{curr_name1} ({curr_sid1})"
                elif curr_name1:
                    p1 = curr_name1
                elif curr_sid1:
                    p1 = f"دانشجو ({curr_sid1})"

                p2 = ""
                if curr_name2 and curr_sid2:
                    p2 = f"{curr_name2} ({curr_sid2})"
                elif curr_name2:
                    p2 = curr_name2
                elif curr_sid2:
                    p2 = f"دانشجو ({curr_sid2})"

                owner_parts = [p for p in [p1, p2] if p]

                if owner_parts:
                    current_owner_info = " و ".join(owner_parts)
                    status = "allocated"
                    is_in_lottery = False
                    capacity = 2 if len(owner_parts) > 1 else 1
                    floor1_allocated += 1
                else:
                    current_owner_info = None
                    status = "available"
                    is_in_lottery = True
                    capacity = 1
                    floor1_available += 1

                # Upsert into DB
                if locker_str in existing_lockers:
                    lk = existing_lockers[locker_str]
                    lk.location = location
                    lk.status = status
                    lk.capacity = capacity
                    lk.is_in_lottery = is_in_lottery
                    lk.previous_owner_info = previous_owner_info
                    lk.current_owner_info = current_owner_info
                    if status == "available":
                        lk.key_settled = True
                    else:
                        lk.key_settled = False
                    updated_count += 1
                else:
                    lk = Locker(
                        locker_number=locker_str,
                        location=location,
                        status=status,
                        capacity=capacity,
                        is_in_lottery=is_in_lottery,
                        previous_owner_info=previous_owner_info,
                        current_owner_info=current_owner_info,
                        key_settled=(status == "available")
                    )
                    session.add(lk)
                    existing_lockers[locker_str] = lk
                    created_count += 1

        # --- Process Floor 2 (2001-2160 & 2162-2212) ---
        print("\n📥 در حال ایجاد و بررسی کمدهای طبقه دوم...")
        floor2_ranges = [
            (range(2001, 2161), "راهرو شمالی طبقه دوم"),
            (range(2162, 2213), "راهرو جنوبی طبقه دوم")
        ]

        for r, loc in floor2_ranges:
            for num in r:
                locker_str = str(num)
                floor2_total += 1

                if locker_str in existing_lockers:
                    lk = existing_lockers[locker_str]
                    lk.location = loc
                    # If locker was not previously assigned to a real user in the bot, set standard defaults
                    if not lk.allocated_user_id and not lk.current_owner_info:
                        lk.status = "available"
                        lk.is_in_lottery = True
                        lk.capacity = 1
                        lk.key_settled = True
                    updated_count += 1
                else:
                    lk = Locker(
                        locker_number=locker_str,
                        location=loc,
                        status="available",
                        capacity=1,
                        is_in_lottery=True,
                        previous_owner_info=None,
                        current_owner_info=None,
                        key_settled=True
                    )
                    session.add(lk)
                    existing_lockers[locker_str] = lk
                    created_count += 1

        await session.commit()

    print("\n" + "=" * 60)
    print("✨ نتیجه و گزارش نهایی واردسازی کمدها:")
    print("=" * 60)
    print(f"🏢 طبقه اول: {floor1_total} کمد پردازش شد.")
    print(f"   🔴 واگذار شده (دارای صاحب): {floor1_allocated} کمد")
    print(f"   🟢 آزاد (ورود به قرعه‌کشی): {floor1_available} کمد")
    print(f"🏢 طبقه دوم: {floor2_total} کمد بررسی/ثبت شد (تماماً آزاد و آماده قرعه‌کشی).")
    print("-" * 60)
    print(f"➕ کمدهای جدید ایجاد شده: {created_count}")
    print(f"🔄 کمدهای به‌روزرسانی شده: {updated_count}")
    print(f"📦 مجموع کل کمدهای فعال در سامانه: {len(existing_lockers)}")
    print("=" * 60)
    print("🎉 واردسازی اطلاعات با موفقیت به پایان رسید.")

if __name__ == "__main__":
    asyncio.run(import_lockers())
