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
    print("Running Database Migration v3 on Neon PostgreSQL...")
    async with engine.begin() as conn:
        print("- Adding is_in_lottery to lockers table...")
        await conn.execute(text("ALTER TABLE lockers ADD COLUMN IF NOT EXISTS is_in_lottery BOOLEAN DEFAULT TRUE;"))
        await conn.execute(text("UPDATE lockers SET is_in_lottery = TRUE WHERE is_in_lottery IS NULL;"))

        print("- Ensuring location column defaults to '-' in lockers...")
        await conn.execute(text("ALTER TABLE lockers ALTER COLUMN location DROP DEFAULT;"))
        await conn.execute(text("ALTER TABLE lockers ALTER COLUMN location SET DEFAULT '-';"))
        await conn.execute(text("UPDATE lockers SET location = '-' WHERE location IS NULL OR location = '';"))

        print("- Migrating capacity column to INTEGER in lockers...")
        res = await conn.execute(text("""
            SELECT data_type FROM information_schema.columns 
            WHERE table_name = 'lockers' AND column_name = 'capacity';
        """))
        dt = res.scalar()
        print(f"  Current capacity type: {dt}")
        if dt in ('character varying', 'text'):
            await conn.execute(text("ALTER TABLE lockers ALTER COLUMN capacity DROP DEFAULT;"))
            await conn.execute(text("""
                ALTER TABLE lockers ALTER COLUMN capacity TYPE INTEGER 
                USING (CASE WHEN capacity = 'دونفره' THEN 2 ELSE 1 END);
            """))
        await conn.execute(text("ALTER TABLE lockers ALTER COLUMN capacity SET DEFAULT 1;"))
        await conn.execute(text("UPDATE lockers SET capacity = 1 WHERE capacity IS NULL;"))

    print("[OK] Migration v3 completed successfully!")

if __name__ == "__main__":
    asyncio.run(run_migration())
