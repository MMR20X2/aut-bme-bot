import os, sys
if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import asyncio
from sqlalchemy import text
from database.db import engine

async def check():
    async with engine.begin() as conn:
        res = await conn.execute(text("SELECT DISTINCT capacity FROM lockers"))
        print([r[0] for r in res.fetchall()])

if __name__ == "__main__":
    asyncio.run(check())
