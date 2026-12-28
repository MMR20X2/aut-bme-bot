import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import asyncio
import os

# Add root directory to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.export import export_lockers_to_excel

async def main():
    print("[TEST] Starting export_lockers_to_excel test...")
    stream = await export_lockers_to_excel()
    file_bytes = stream.getvalue()
    size = len(file_bytes)
    print(f"[TEST] Excel stream generated. Byte size: {size}")

    assert size > 1000, f"Expected size > 1000, got {size}"
    print(f"[SUCCESS] Verification passed: stream size is {size} bytes (> 1000 bytes).")

if __name__ == "__main__":
    asyncio.run(main())
