"""
Database initialization and seed script.
Creates all tables and seeds essential categories and sample books/lockers.
"""
import asyncio
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from database.db import engine, Base, async_session_factory
from database.models import User, Book, Locker, LockerLotteryPeriod
from config import settings

async def init_database():
    print("Connecting to database...")
    async with engine.begin() as conn:
        print("Creating database schema...")
        await conn.run_sync(Base.metadata.create_all)
        print("Schema created successfully!")

    # Seed initial sample data if empty
    async with async_session_factory() as session:
        # Check if books exist
        from sqlalchemy import select
        res = await session.execute(select(Book))
        books = res.scalars().all()
        if not books:
            print("Seeding initial course books...")
            sample_books = [
                # مهندسی پزشکی
                Book(title="مبانی مهندسی پزشکی و ابزار دقیق", author="جان جی. وبستر", volume="۱", edition="چهارم", category="bme_general", course_name="مقدمه‌ای بر مهندسی پزشکی", total_quantity=5, available_quantity=5, has_digital=True),
                Book(title="پردازش سیگنال‌های زیستی", author="یوگن بلکر", volume="۱", edition="دوم", category="bme_bioelectric", course_name="پردازش سیگنال‌های حیاتی", total_quantity=3, available_quantity=3, has_digital=True),
                Book(title="بیومکانیک سیستم‌های اسکلتی عضلانی", author="هربرت هاست", volume="۱", edition="سوم", category="bme_biomechanic", course_name="بیومکانیک ۱", total_quantity=4, available_quantity=4, has_digital=False),
                Book(title="مبانی زیست‌مواد", author="بدیع قاسم‌پور", volume="۱", edition="اول", category="bme_biomaterial", course_name="زیست‌مواد مقدماتی", total_quantity=4, available_quantity=4, has_digital=False),
                
                # ریاضی
                Book(title="حساب دیفرانسیل و انتگرال", author="جیمز استوارت", volume="۱", edition="هشتم", category="math", course_name="ریاضی ۱", total_quantity=8, available_quantity=8, has_digital=True),
                Book(title="حساب دیفرانسیل و انتگرال توابع چندمتغیره", author="جیمز استوارت", volume="۲", edition="هشتم", category="math", course_name="ریاضی ۲", total_quantity=6, available_quantity=6, has_digital=True),
                Book(title="مفاهیم آمار و احتمالات مهندسی", author="شلدون راس", volume="۱", edition="چهارم", category="math", course_name="آمار و احتمالات مهندسی", total_quantity=5, available_quantity=5, has_digital=False),
                Book(title="معادلات دیفرانسیل و مسائل مقدار مرزی", author="بویس و دیپریما", volume="۱", edition="دهم", category="math", course_name="معادلات دیفرانسیل", total_quantity=5, available_quantity=5, has_digital=True),
                Book(title="ریاضیات مهندسی پیشرفته", author="اروین کرویت سیک", volume="۱", edition="نهم", category="math", course_name="ریاضیات مهندسی", total_quantity=5, available_quantity=5, has_digital=True),
                Book(title="تحلیل عددی و محاسبات عددی", author="دکتر نیکوکار", volume="۱", edition="اول", category="math", course_name="محاسبات عددی", total_quantity=4, available_quantity=4, has_digital=False),

                # فیزیک
                Book(title="مبانی فیزیک - مکانیک", author="هالیدی، رزنیک، واکر", volume="۱", edition="یازدهم", category="physics", course_name="فیزیک ۱", total_quantity=7, available_quantity=7, has_digital=True),
                Book(title="مبانی فیزیک - الکتریسیته و مغناطیس", author="هالیدی، رزنیک، واکر", volume="۲", edition="یازدهم", category="physics", course_name="فیزیک ۲", total_quantity=7, available_quantity=7, has_digital=True),

                # عمومی و معارف
                Book(title="اندیشه اسلامی ۱", author="آیت‌الله سبحانی", volume="۱", edition="اول", category="islamic", course_name="دروس معارف", total_quantity=10, available_quantity=10, has_digital=True),
                Book(title="فارسی عمومی دانشگاهی", author="گروه ادبیات", volume="۱", edition="اول", category="general", course_name="فارسی", total_quantity=10, available_quantity=10, has_digital=True),
                Book(title="تربیت بدنی دانشگاهی و سلامت", author="دکتر حمید رجبی", volume="۱", edition="اول", category="general", course_name="تربیت بدنی ۱", total_quantity=6, available_quantity=6, has_digital=False),
            ]
            session.add_all(sample_books)
            await session.commit()
            print(f"Seeded {len(sample_books)} sample books!")

        # Check if lockers exist
        res = await session.execute(select(Locker))
        lockers = res.scalars().all()
        if not lockers:
            print("Seeding initial lockers (101 to 130)...")
            initial_lockers = [
                Locker(locker_number=str(i), location=f"راهروی غربی طبقه اول - کمد {i}", status="available", key_settled=True)
                for i in range(101, 131)
            ]
            session.add_all(initial_lockers)
            await session.commit()
            print(f"Seeded {len(initial_lockers)} lockers!")

        # Check if lottery period exists
        res = await session.execute(select(LockerLotteryPeriod))
        period = res.scalars().first()
        if not period:
            period = LockerLotteryPeriod(
                title="فراخوان ثبت‌نام کمد دانشجویی - نیمسال تحصیلی جاری",
                is_open=True,
                cost=settings.LOCKER_PRICE,
                cost_amount=settings.LOCKER_PRICE,
                card_number=settings.PAYMENT_CARD_NUMBER,
                card_holder=settings.PAYMENT_CARD_OWNER,
                deadline_hours=48
            )
            session.add(period)
            await session.commit()
            print("Seeded active locker lottery period!")

    await engine.dispose()
    print("Database initialization complete.")

if __name__ == "__main__":
    asyncio.run(init_database())
