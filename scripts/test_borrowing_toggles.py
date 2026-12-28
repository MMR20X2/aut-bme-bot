import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import asyncio
from sqlalchemy import select
from database.db import async_session_factory
from database.models import (
    Book,
    is_global_borrowing_enabled,
    set_global_borrowing_enabled,
    SystemSetting
)

async def test_toggles():
    async with async_session_factory() as session:
        # Test 1: Global borrowing status
        initial_status = await is_global_borrowing_enabled(session)
        print(f"Test 1 - Initial global borrowing status: {initial_status}")

        await set_global_borrowing_enabled(session, False)
        await session.commit()
        status_after_false = await is_global_borrowing_enabled(session)
        print(f"Test 1 - Global status after set to False: {status_after_false}")
        assert status_after_false is False, "Expected False"

        await set_global_borrowing_enabled(session, True)
        await session.commit()
        status_after_true = await is_global_borrowing_enabled(session)
        print(f"Test 1 - Global status after set to True: {status_after_true}")
        assert status_after_true is True, "Expected True"

        # Test 2: Per-book borrowing status
        book_res = await session.execute(select(Book).limit(1))
        book = book_res.scalars().first()
        if book:
            print(f"Test 2 - Testing book: '{book.title}' (ID: {book.id})")
            initial_book_borrowable = book.is_borrowable
            print(f"Initial book.is_borrowable: {initial_book_borrowable}")

            # Toggle
            book.is_borrowable = not initial_book_borrowable
            await session.commit()
            print(f"Book.is_borrowable after toggle: {book.is_borrowable}")
            assert book.is_borrowable == (not initial_book_borrowable)

            # Revert
            book.is_borrowable = initial_book_borrowable
            await session.commit()
            print(f"Book.is_borrowable reverted back: {book.is_borrowable}")
            assert book.is_borrowable == initial_book_borrowable
            print(f"Book.is_available property test: {book.is_available}")

    print("ALL TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(test_toggles())
