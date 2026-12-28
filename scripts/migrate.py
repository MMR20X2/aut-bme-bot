import asyncio
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy import text
from database.db import engine

async def migrate():
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE lockers ADD COLUMN IF NOT EXISTS capacity VARCHAR(50) DEFAULT 'تک‌نفره';"))
        print("Capacity column added/verified successfully.")

if __name__ == "__main__":
    asyncio.run(migrate())
