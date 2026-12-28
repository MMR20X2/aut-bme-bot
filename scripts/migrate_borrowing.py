import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import asyncio
from sqlalchemy import text
from database.db import engine

async def migrate():
    async with engine.begin() as conn:
        print("Checking books table columns...")
        await conn.execute(text("ALTER TABLE books ADD COLUMN IF NOT EXISTS is_borrowable BOOLEAN DEFAULT TRUE;"))
        # If is_active_for_loan exists, sync values
        try:
            await conn.execute(text("UPDATE books SET is_borrowable = is_active_for_loan WHERE is_borrowable IS NULL AND is_active_for_loan IS NOT NULL;"))
        except Exception as e:
            print(f"Sync error (can ignore if is_active_for_loan didn't exist): {e}")
        await conn.execute(text("UPDATE books SET is_borrowable = TRUE WHERE is_borrowable IS NULL;"))

        print("Checking system_settings table...")
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS system_settings (
                key VARCHAR(100) PRIMARY KEY,
                value VARCHAR(255) NOT NULL DEFAULT 'true',
                updated_at TIMESTAMPTZ DEFAULT NOW()
            );
        """))
        await conn.execute(text("""
            INSERT INTO system_settings (key, value)
            VALUES ('is_library_borrowing_enabled', 'true')
            ON CONFLICT (key) DO NOTHING;
        """))
        print("Migration completed successfully.")

if __name__ == "__main__":
    asyncio.run(migrate())
