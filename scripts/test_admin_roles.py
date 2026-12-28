import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import asyncio
from config import settings
from keyboards.keyboards import get_admin_main_keyboard
from handlers.admin import is_admin_user
from handlers.lockers import (
    LOCKER_CARD_NUMBER as L_CARD,
    LOCKER_CARD_HOLDER as L_HOLDER,
    LOCKER_PRICE as L_PRICE,
    is_admin_user as lockers_is_admin_user,
)
from services.lottery import (
    LOCKER_CARD_NUMBER as LOT_CARD,
    LOCKER_CARD_HOLDER as LOT_HOLDER,
    LOCKER_PRICE as LOT_PRICE,
)


async def run_tests():
    print("--- Test 1: Admin Permission Verification ---")
    head_admin_id = settings.primary_admin_id
    sub_admin_id = settings.locker_admin_id_list[0] if settings.locker_admin_id_list else 0

    if head_admin_id:
        assert is_admin_user(head_admin_id) is True
        print("OK: Head admin recognized.")
    else:
        print("SKIP: ADMIN_IDS / ADMIN_TELEGRAM_ID not configured in environment.")

    if sub_admin_id:
        assert is_admin_user(sub_admin_id) is True
        assert lockers_is_admin_user(sub_admin_id) is True
        print("OK: Locker/auth sub-admin recognized.")
    else:
        print("SKIP: LOCKER_ADMIN_IDS / LOCKER_AUTH_ADMIN_ID not configured in environment.")

    assert is_admin_user(999999999) is False
    print("OK: Unknown user rejected.")

    print("\n--- Test 2: Sub-Admin Keyboard Filtering ---")
    if sub_admin_id and sub_admin_id != head_admin_id:
        subadmin_kb = get_admin_main_keyboard(sub_admin_id)
        callbacks = [btn.callback_data for row in subadmin_kb.inline_keyboard for btn in row]
        assert "admin_verify_students" in callbacks
        assert "admin_lockers" in callbacks
        assert "admin_subpanel_library" not in callbacks
        assert "admin_subpanel_sports" not in callbacks
        assert "admin_broadcast" not in callbacks
        print("OK: Sub-admin keyboard shows only Auth and Lockers sub-panels.")
    else:
        print("SKIP: Distinct sub-admin ID not configured.")

    print("\n--- Test 3: Super Admin Keyboard ---")
    super_kb = get_admin_main_keyboard(head_admin_id or None)
    super_callbacks = [btn.callback_data for row in super_kb.inline_keyboard for btn in row]
    assert "admin_subpanel_library" in super_callbacks
    assert "admin_subpanel_lockers" in super_callbacks
    assert "admin_subpanel_sports" in super_callbacks
    assert "admin_broadcast" in super_callbacks
    print("OK: Super Admin keyboard has full access.")

    print("\n--- Test 4: Payment Constants Match Config ---")
    assert L_CARD == settings.PAYMENT_CARD_NUMBER
    assert L_HOLDER == settings.PAYMENT_CARD_OWNER
    assert L_PRICE == settings.LOCKER_PRICE
    assert LOT_CARD == settings.PAYMENT_CARD_NUMBER
    assert LOT_HOLDER == settings.PAYMENT_CARD_OWNER
    assert LOT_PRICE == settings.LOCKER_PRICE
    print("OK: Payment config consistent across handlers and services.")

    print("\nALL CONFIG & ROLE CHECKS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    asyncio.run(run_tests())
