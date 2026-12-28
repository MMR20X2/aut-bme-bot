import os
import sys
import asyncio
import openpyxl

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text, select
from database.db import engine, async_session_factory
from database.models import Locker

def clean_sid(val) -> str:
    if val is None:
        return ""
    v = str(val).strip()
    if v.endswith(".0"):
        v = v[:-2]
    return "" if v == "0" else v

async def main():
    print("=" * 65)
    print("🚀 اجرای اسکریپت واردسازی جامع کمدهای دانشکده مهندسی پزشکی")
    print("=" * 65)

    # 1. Database schema migration & cleanup
    async with engine.begin() as conn:
        print("🔹 ۱. بررسی ستون current_owner_info...")
        await conn.execute(text("ALTER TABLE lockers ADD COLUMN IF NOT EXISTS current_owner_info VARCHAR(300);"))

        print("🔹 ۲. پاکسازی کمدهای تستی (شماره ۱۰۱ تا ۱۳۰)...")
        # Ensure foreign keys from applications don't cause constraint errors
        await conn.execute(text("""
            UPDATE locker_applications 
            SET allocated_locker_id = NULL 
            WHERE allocated_locker_id IN (
                SELECT id FROM lockers 
                WHERE locker_number ~ '^[0-9]+$' AND CAST(locker_number AS INTEGER) BETWEEN 101 AND 130
            );
        """))

        del_res = await conn.execute(text("""
            DELETE FROM lockers 
            WHERE locker_number ~ '^[0-9]+$' AND CAST(locker_number AS INTEGER) BETWEEN 101 AND 130;
        """))
        print(f"   ✅ تعداد {del_res.rowcount} کمد تستی حذف شدند.")

    # 2. Read lockers Excel file (Sheet1)
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    excel_path = os.getenv("LOCKERS_EXCEL_PATH", os.path.join(base_dir, "lockers_data.xlsx"))

    if not os.path.exists(excel_path):
        print(f"❌ فایل اکسل در مسیر {excel_path} یافت نشد!")
        return

    print(f"\n🔹 ۳. بارگذاری فایل اکسل: {os.path.basename(excel_path)}...")
    wb = openpyxl.load_workbook(excel_path, data_only=True)
    ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.active

    headers = [cell.value for cell in ws[1]]
    header_map = {str(h).strip(): idx for idx, h in enumerate(headers) if h is not None}

    def get_val(row, col_name, alt_names=None):
        if col_name in header_map and header_map[col_name] < len(row):
            val = row[header_map[col_name]]
            if val is not None and str(val).strip():
                return str(val).strip()
        if alt_names:
            for alt in alt_names:
                if alt in header_map and header_map[alt] < len(row):
                    val = row[header_map[alt]]
                    if val is not None and str(val).strip():
                        return str(val).strip()
        return ""

    async with async_session_factory() as session:
        # Load existing lockers
        res = await session.execute(select(Locker))
        existing_lockers = {str(l.locker_number).strip(): l for l in res.scalars().all()}
        print(f"ℹ️ تعداد کمدهای موجود در سیستم: {len(existing_lockers)}")

        created_f1 = 0
        updated_f1 = 0
        f1_allocated = 0
        f1_available = 0

        created_f2 = 0
        updated_f2 = 0

        # --- Process Floor 1 (1001-1212) ---
        print("\n📥 در حال پردازش و ثبت کمدهای طبقه اول (۱۰۰۱ تا ۱۲۱۲)...")
        for row in ws.iter_rows(min_row=2, values_only=True):
            raw_num = clean_sid(get_val(row, 'F'))
            if not raw_num.isdigit():
                continue
            num = int(raw_num)
            if not (1001 <= num <= 1212):
                continue

            locker_str = str(num)

            # Location
            if 1001 <= num <= 1164:
                location = "راهرو شمالی طبقه اول"
            else:
                location = "راهرو جنوبی طبقه اول"

            # Owner 1 & 2
            name1 = get_val(row, 'دارنده فعلی کمد')
            sid1 = clean_sid(get_val(row, 'شماره دانشجویی'))
            name2 = get_val(row, 'دارنده دوم')
            sid2 = clean_sid(get_val(row, 'شمارهع دانشجویی دوم', ['شماره دانشجویی دوم']))

            p1 = f"{name1} ({sid1})" if (name1 and sid1) else (name1 or (f"({sid1})" if sid1 else ""))
            p2 = f"{name2} ({sid2})" if (name2 and sid2) else (name2 or (f"({sid2})" if sid2 else ""))

            if p1:
                if p2:
                    current_owner_info = f"{p1} و {p2}"
                    capacity = 2
                else:
                    current_owner_info = p1
                    capacity = 1
                status = 'allocated'
                is_in_lottery = False
                f1_allocated += 1
            elif p2:
                current_owner_info = p2
                capacity = 1
                status = 'allocated'
                is_in_lottery = False
                f1_allocated += 1
            else:
                current_owner_info = None
                status = 'available'
                is_in_lottery = True
                capacity = 1
                f1_available += 1

            # Previous Owner
            prev_name = get_val(row, 'دارنده قبلی کمد')
            prev_sid = clean_sid(get_val(row, 'شماره دانشجویی2'))
            settle_date = get_val(row, 'تاریخ تسویه')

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

            # Upsert Floor 1
            if locker_str in existing_lockers:
                lk = existing_lockers[locker_str]
                lk.location = location
                lk.status = status
                lk.capacity = capacity
                lk.is_in_lottery = is_in_lottery
                lk.previous_owner_info = previous_owner_info
                lk.current_owner_info = current_owner_info
                lk.key_settled = (status == 'available')
                updated_f1 += 1
            else:
                lk = Locker(
                    locker_number=locker_str,
                    location=location,
                    status=status,
                    capacity=capacity,
                    is_in_lottery=is_in_lottery,
                    previous_owner_info=previous_owner_info,
                    current_owner_info=current_owner_info,
                    key_settled=(status == 'available')
                )
                session.add(lk)
                existing_lockers[locker_str] = lk
                created_f1 += 1

        # --- Process Floor 2 in DISABLED state (2001-2160 & 2162-2212) ---
        print("\n📥 در حال ثبت کمدهای طبقه دوم در وضعیت غیرفعال (Disabled)...")
        floor2_ranges = [
            (range(2001, 2161), "راهرو شمالی طبقه دوم"),
            (range(2162, 2213), "راهرو جنوبی طبقه دوم")
        ]

        for r, loc in floor2_ranges:
            for num in r:
                locker_str = str(num)
                if locker_str in existing_lockers:
                    lk = existing_lockers[locker_str]
                    lk.location = loc
                    lk.status = 'disabled'
                    lk.is_in_lottery = False
                    lk.capacity = 1
                    lk.current_owner_info = None
                    lk.previous_owner_info = None
                    lk.key_settled = True
                    updated_f2 += 1
                else:
                    lk = Locker(
                        locker_number=locker_str,
                        location=loc,
                        status='disabled',
                        capacity=1,
                        is_in_lottery=False,
                        previous_owner_info=None,
                        current_owner_info=None,
                        key_settled=True
                    )
                    session.add(lk)
                    existing_lockers[locker_str] = lk
                    created_f2 += 1

        await session.commit()

    print("\n" + "=" * 65)
    print("📊 گزارش نهایی واردسازی و وضعیت کمدها:")
    print("=" * 65)
    print("🏢 طبقه اول (۱۰۰۱ تا ۱۲۱۲): ۲۱۲ کمد")
    print(f"   🔴 واگذار شده (دارای صاحب فعلی): {f1_allocated} کمد")
    print(f"   🟢 آزاد (شرکت در قرعه‌کشی): {f1_available} کمد")
    print(f"   (ایجاد شده: {created_f1} | به‌روزرسانی شده: {updated_f1})")
    print("\n🏢 طبقه دوم (۲۰۱۱ تا ۲۱۶۰ و ۲۱۶۲ تا ۲۲۱۲): ۲۱۱ کمد")
    print(f"   🔒 وضعیت: تماماً غیرفعال (Disabled - عدم شرکت در قرعه‌کشی)")
    print(f"   (ایجاد شده: {created_f2} | به‌روزرسانی شده: {updated_f2})")
    print("-" * 65)
    print(f"📦 مجموع کل کمدهای پایگاه داده: {len(existing_lockers)}")
    print("=" * 65)
    print("✅ واردسازی با موفقیت انجام شد.")

if __name__ == "__main__":
    asyncio.run(main())
