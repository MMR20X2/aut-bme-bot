import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from sqlalchemy import text
from database.db import engine

async def run_migration():
    print("Running Database Migration v2 on Neon PostgreSQL...")
    async with engine.begin() as conn:
        # 1. Users table
        print("- Updating users table...")
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS entrance_year VARCHAR(10);"))
        await conn.execute(text("""
            UPDATE users SET entrance_year = SUBSTRING(student_id, 1, 3) 
            WHERE student_id IS NOT NULL AND (entrance_year IS NULL OR entrance_year = '');
        """))

        # 2. Lockers table
        print("- Updating lockers table...")
        await conn.execute(text("ALTER TABLE lockers ADD COLUMN IF NOT EXISTS previous_owner_info TEXT;"))

        # 3. Locker lottery periods table
        print("- Updating locker_lottery_periods table...")
        await conn.execute(text("ALTER TABLE locker_lottery_periods ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;"))
        await conn.execute(text("ALTER TABLE locker_lottery_periods ADD COLUMN IF NOT EXISTS target_locker_count INTEGER DEFAULT 50;"))
        await conn.execute(text("ALTER TABLE locker_lottery_periods ADD COLUMN IF NOT EXISTS allowed_entrance_years VARCHAR(100) DEFAULT '';"))
        await conn.execute(text("ALTER TABLE locker_lottery_periods ADD COLUMN IF NOT EXISTS cost VARCHAR(100) DEFAULT '220,000 Tomans';"))

        # 4. Locker applications table
        print("- Updating locker_applications table...")
        res = await conn.execute(text("""
            SELECT column_name FROM information_schema.columns 
            WHERE table_name = 'locker_applications' AND column_name IN ('user_id', 'user_id_1', 'partner_user_id', 'user_id_2', 'receipt_file_id', 'receipt_photo_file_id');
        """))
        cols = [r[0] for r in res.fetchall()]
        print(f"  Existing cols: {cols}")

        if 'user_id' in cols and 'user_id_1' not in cols:
            await conn.execute(text("ALTER TABLE locker_applications RENAME COLUMN user_id TO user_id_1;"))
        elif 'user_id_1' not in cols:
            await conn.execute(text("ALTER TABLE locker_applications ADD COLUMN user_id_1 BIGINT REFERENCES users(id) ON DELETE CASCADE;"))

        if 'partner_user_id' in cols and 'user_id_2' not in cols:
            await conn.execute(text("ALTER TABLE locker_applications RENAME COLUMN partner_user_id TO user_id_2;"))
        elif 'user_id_2' not in cols:
            await conn.execute(text("ALTER TABLE locker_applications ADD COLUMN user_id_2 BIGINT REFERENCES users(id) ON DELETE SET NULL;"))

        if 'receipt_photo_file_id' in cols and 'receipt_file_id' not in cols:
            await conn.execute(text("ALTER TABLE locker_applications RENAME COLUMN receipt_photo_file_id TO receipt_file_id;"))
        elif 'receipt_file_id' not in cols:
            await conn.execute(text("ALTER TABLE locker_applications ADD COLUMN receipt_file_id VARCHAR(255);"))

        await conn.execute(text("ALTER TABLE locker_applications ADD COLUMN IF NOT EXISTS lottery_rank INTEGER;"))
        await conn.execute(text("ALTER TABLE locker_applications ADD COLUMN IF NOT EXISTS settlement_time_notice VARCHAR(255);"))

        # 5. Books table
        print("- Updating books table...")
        await conn.execute(text("ALTER TABLE books ADD COLUMN IF NOT EXISTS is_active_for_loan BOOLEAN DEFAULT TRUE;"))

        # 6. Book loans table
        print("- Updating book_loans table...")
        await conn.execute(text("ALTER TABLE book_loans ADD COLUMN IF NOT EXISTS loan_date TIMESTAMPTZ;"))
        await conn.execute(text("ALTER TABLE book_loans ADD COLUMN IF NOT EXISTS due_date TIMESTAMPTZ;"))
        await conn.execute(text("ALTER TABLE book_loans ADD COLUMN IF NOT EXISTS handover_confirmed_at TIMESTAMPTZ;"))

        # 7. Create sports tables
        print("- Creating sports_sessions and sports_registrations tables if not exists...")
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS sports_sessions (
                id SERIAL PRIMARY KEY,
                title VARCHAR(200) NOT NULL,
                description TEXT,
                capacity INTEGER,
                reserve_capacity INTEGER DEFAULT 0,
                cost BIGINT DEFAULT 0,
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS sports_registrations (
                id SERIAL PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES sports_sessions(id) ON DELETE CASCADE,
                user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                status VARCHAR(50) DEFAULT 'applied',
                receipt_file_id VARCHAR(255),
                created_at TIMESTAMPTZ DEFAULT NOW()
            );
        """))

    print("[OK] Migration v2 completed successfully!")

if __name__ == "__main__":
    asyncio.run(run_migration())
