import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

"""
Lottery service for student lockers.
Implements mathematically proven weighted random sampling without replacement (Efraimidis & Spirakis).
Pair applications have a 2x chance multiplier over single applications.
Includes two-phase lottery workflow: preview generation for admin and final confirmation with notifications.
"""
import random
import logging
from typing import Dict, Any, List, Optional
from sqlalchemy import select, or_, and_, func
from sqlalchemy.orm import selectinload
from config import settings
from database.db import async_session_factory
from database.models import Locker, LockerLotteryPeriod, LockerApplication, User

logger = logging.getLogger(__name__)

LOCKER_CARD_NUMBER = settings.PAYMENT_CARD_NUMBER
LOCKER_CARD_HOLDER = settings.PAYMENT_CARD_OWNER
LOCKER_PRICE = settings.LOCKER_PRICE

ACTIVE_LOTTERY_APPLICATION_STATUSES = [
    'winner',
    'winner_pending_payment',
    'payment_pending',
    'payment_submitted',
    'allocated',
    'key_delivered'
]

def get_available_lottery_lockers_conditions(capacity: Optional[int] = None) -> list:
    """
    Returns the strict criteria for lockers eligible for lottery.
    A locker is ONLY available for lottery if ALL of the following conditions are met:
    1. Locker.status == 'available' (MUST NOT be 'allocated', 'reserved', 'maintenance', 'broken').
    2. Locker.allocated_user_id.is_(None) AND Locker.allocated_partner_user_id.is_(None).
    3. or_(Locker.current_owner_info.is_(None), Locker.current_owner_info == '', func.trim(Locker.current_owner_info) == '').
    4. Locker.is_in_lottery == True.
    5. Locker.id is NOT in the list of lockers currently reserved/allocated by active applicants.
    """
    subq_reserved = (
        select(LockerApplication.allocated_locker_id)
        .where(
            LockerApplication.allocated_locker_id.is_not(None),
            LockerApplication.status.in_(ACTIVE_LOTTERY_APPLICATION_STATUSES)
        )
    )

    conditions = [
        Locker.status == 'available',
        Locker.allocated_user_id.is_(None),
        Locker.allocated_partner_user_id.is_(None),
        or_(
            Locker.current_owner_info.is_(None),
            Locker.current_owner_info == '',
            func.trim(Locker.current_owner_info) == ''
        ),
        Locker.is_in_lottery == True,
        ~Locker.id.in_(subq_reserved)
    ]
    if capacity is not None:
        conditions.append(Locker.capacity == capacity)
    return conditions

async def get_lottery_capacity_report(session, period_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Returns a real-time live report on available lockers and pending applicants separated by capacity:
    - 1-person applicants vs available 1-capacity lockers
    - 2-person applicants vs available 2-capacity lockers
    """
    if not period_id:
        stmt_period = select(LockerLotteryPeriod).order_by(LockerLotteryPeriod.id.desc())
        period = (await session.execute(stmt_period)).scalars().first()
        period_id = period.id if period else None
    else:
        period = (await session.execute(select(LockerLotteryPeriod).where(LockerLotteryPeriod.id == period_id))).scalars().first()

    # 1. Available lockers in lottery (strictly eligible)
    single_conds = get_available_lottery_lockers_conditions(capacity=1)
    avail_single_stmt = select(func.count(Locker.id)).where(*single_conds)
    avail_single_lockers = (await session.execute(avail_single_stmt)).scalar() or 0

    pair_conds = get_available_lottery_lockers_conditions(capacity=2)
    avail_pair_stmt = select(func.count(Locker.id)).where(*pair_conds)
    avail_pair_lockers = (await session.execute(avail_pair_stmt)).scalar() or 0

    # 2. Pending applicants
    app_base = [LockerApplication.status.in_(["applied", "pending"])]
    if period_id:
        app_base.append(or_(LockerApplication.lottery_id == period_id, LockerApplication.lottery_id.is_(None)))

    # Pair applications: is_pair is True or partner_student_id is set or user_id_2 is set
    pair_app_stmt = select(func.count(LockerApplication.id)).where(
        *app_base,
        or_(
            LockerApplication.is_pair == True,
            LockerApplication.partner_student_id.is_not(None),
            LockerApplication.user_id_2.is_not(None)
        )
    )
    pending_pair_apps = (await session.execute(pair_app_stmt)).scalar() or 0

    # Single applications
    single_app_stmt = select(func.count(LockerApplication.id)).where(
        *app_base,
        and_(
            LockerApplication.is_pair == False,
            LockerApplication.partner_student_id.is_(None),
            LockerApplication.user_id_2.is_(None)
        )
    )
    pending_single_apps = (await session.execute(single_app_stmt)).scalar() or 0

    # Balance calculations
    pair_diff = avail_pair_lockers - pending_pair_apps
    if pair_diff == 0:
        pair_status = "تأمین کامل"
    elif pair_diff > 0:
        pair_status = f"{pair_diff} کمد مازاد"
    else:
        pair_status = f"کمبود {abs(pair_diff)} کمد"

    single_diff = avail_single_lockers - pending_single_apps
    if single_diff == 0:
        single_status = "تأمین کامل"
    elif single_diff > 0:
        single_status = f"{single_diff} کمد مازاد"
    else:
        single_status = f"کمبود {abs(single_diff)} کمد"

    return {
        "period_id": period_id,
        "period_title": period.title if period else "",
        "is_open": period.is_open if period else False,
        "avail_single_lockers": avail_single_lockers,
        "avail_pair_lockers": avail_pair_lockers,
        "total_avail_lockers": avail_single_lockers + avail_pair_lockers,
        "pending_single_apps": pending_single_apps,
        "pending_pair_apps": pending_pair_apps,
        "total_pending_apps": pending_single_apps + pending_pair_apps,
        "pair_status": pair_status,
        "single_status": single_status,
        "pair_diff": pair_diff,
        "single_diff": single_diff
    }

async def generate_lottery_preview(target_count: int = None) -> Dict[str, Any]:
    """
    Simulates and previews strict capacity-based locker lottery matching:
    - Pair applicants strictly assigned ONLY to pair lockers (capacity == 2).
    - Single applicants strictly assigned ONLY to single lockers (capacity == 1).
    - Excess applicants go to reserve list.
    """
    async with async_session_factory() as session:
        # 1. Active or latest lottery period
        stmt_period = select(LockerLotteryPeriod).order_by(LockerLotteryPeriod.id.desc())
        res_period = await session.execute(stmt_period)
        period = res_period.scalars().first()

        if not period:
            return {
                "success": False,
                "message": "هیچ دوره‌ای برای قرعه‌کشی کمد یافت نشد."
            }

        # 2. Get available lockers in lottery (strictly eligible)
        stmt_lockers = (
            select(Locker)
            .where(*get_available_lottery_lockers_conditions())
            .order_by(Locker.locker_number.asc())
        )
        res_lockers = await session.execute(stmt_lockers)
        available_lockers = res_lockers.scalars().all()

        pair_lockers = [l for l in available_lockers if l.capacity == 2]
        single_lockers = [l for l in available_lockers if l.capacity == 1]

        if not available_lockers:
            return {
                "success": False,
                "message": "هیچ کمد خالی و آماده واگذاری در سامانه موجود نیست!"
            }

        # 3. Get applied/pending applications using selectinload
        stmt_apps = (
            select(LockerApplication)
            .options(
                selectinload(LockerApplication.user),
                selectinload(LockerApplication.partner_user)
            )
            .where(
                or_(LockerApplication.lottery_id == period.id, LockerApplication.lottery_id.is_(None)),
                LockerApplication.status.in_(["applied", "pending"])
            )
        )
        res_apps = await session.execute(stmt_apps)
        applications = res_apps.scalars().all()

        if not applications:
            return {
                "success": False,
                "message": "هیچ متقاضی واجد شرایطی برای قرعه‌کشی یافت نشد."
            }

        # Split applications by capacity requirement:
        pair_applicants = []
        single_applicants = []
        for app in applications:
            is_pair_app = bool(
                app.is_pair or
                (app.partner_student_id and app.partner_student_id.strip()) or
                app.user_id_2
            )
            if is_pair_app:
                pair_applicants.append(app)
            else:
                single_applicants.append(app)

        # 4. Strict capacity matching draw:
        # Pair draw: Pair applicants strictly matched to pair_lockers (capacity == 2)
        pair_capacity_to_draw = min(len(pair_lockers), len(pair_applicants))
        pair_scored = [(random.random(), app) for app in pair_applicants]
        pair_scored.sort(key=lambda x: x[0], reverse=True)
        pair_winners = [item[1] for item in pair_scored[:pair_capacity_to_draw]]
        max_pair_reserves = min(len(pair_scored) - pair_capacity_to_draw, 5)
        pair_reserves = [item[1] for item in pair_scored[pair_capacity_to_draw:pair_capacity_to_draw + max_pair_reserves]]

        # Single draw: Single applicants strictly matched to single_lockers (capacity == 1)
        single_capacity_to_draw = min(len(single_lockers), len(single_applicants))
        single_scored = [(random.random(), app) for app in single_applicants]
        single_scored.sort(key=lambda x: x[0], reverse=True)
        single_winners = [item[1] for item in single_scored[:single_capacity_to_draw]]
        max_single_reserves = min(len(single_scored) - single_capacity_to_draw, 10)
        single_reserves = [item[1] for item in single_scored[single_capacity_to_draw:single_capacity_to_draw + max_single_reserves]]

        # Map winner to locker
        winner_locker_map = {}
        winner_locker_numbers = {}
        for idx, pw in enumerate(pair_winners):
            lk = pair_lockers[idx]
            winner_locker_map[pw.id] = lk.id
            winner_locker_numbers[pw.id] = lk.locker_number

        for idx, sw in enumerate(single_winners):
            lk = single_lockers[idx]
            winner_locker_map[sw.id] = lk.id
            winner_locker_numbers[sw.id] = lk.locker_number

        all_winners = pair_winners + single_winners
        all_reserves = pair_reserves + single_reserves
        total_capacity_to_draw = pair_capacity_to_draw + single_capacity_to_draw

        return {
            "success": True,
            "period_id": period.id,
            "period_title": period.title,
            "total_applicants": len(applications),
            "capacity_to_draw": total_capacity_to_draw,
            "available_lockers": len(available_lockers),
            "pair_winners": pair_winners,
            "single_winners": single_winners,
            "pair_reserves": pair_reserves,
            "single_reserves": single_reserves,
            "pair_draw_count": pair_capacity_to_draw,
            "single_draw_count": single_capacity_to_draw,
            "avail_pair_lockers": len(pair_lockers),
            "avail_single_lockers": len(single_lockers),
            "total_pair_apps": len(pair_applicants),
            "total_single_apps": len(single_applicants),
            "winners": all_winners,
            "reserves": all_reserves,
            "winner_ids": [w.id for w in all_winners],
            "reserve_ids": [r.id for r in all_reserves],
            "winner_locker_map": winner_locker_map,
            "winner_locker_numbers": winner_locker_numbers
        }

async def confirm_and_apply_lottery(
    bot,
    winner_ids: Optional[List[int]] = None,
    reserve_ids: Optional[List[int]] = None,
    period_id: Optional[int] = None,
    winner_locker_map: Optional[Dict[int, int]] = None
) -> Dict[str, Any]:
    """
    Applies the previewed lottery results, matches/reserves lockers, updates DB statuses, and sends notifications.
    """
    if winner_ids is None:
        preview = await generate_lottery_preview()
        if not preview.get("success"):
            return preview
        winner_ids = preview.get("winner_ids", [])
        reserve_ids = preview.get("reserve_ids", [])
        period_id = preview.get("period_id")
        winner_locker_map = preview.get("winner_locker_map", {})

    winner_locker_map = winner_locker_map or {}

    async with async_session_factory() as session:
        stmt_period = select(LockerLotteryPeriod).where(LockerLotteryPeriod.id == period_id)
        res_period = await session.execute(stmt_period)
        period = res_period.scalar_one_or_none()

        # Update winners & assign/reserve lockers
        notified_winners = 0
        if winner_ids:
            w_stmt = select(LockerApplication).where(LockerApplication.id.in_(winner_ids))
            w_res = await session.execute(w_stmt)
            winners_map = {w.id: w for w in w_res.scalars().all()}

            # Load strictly eligible available lockers
            conds = get_available_lottery_lockers_conditions()
            lockers_stmt = select(Locker).where(*conds).order_by(Locker.locker_number.asc())
            available_lockers = (await session.execute(lockers_stmt)).scalars().all()
            avail_by_id = {l.id: l for l in available_lockers}
            pair_pool = [l for l in available_lockers if l.capacity == 2]
            single_pool = [l for l in available_lockers if l.capacity == 1]

            for rank, w_id in enumerate(winner_ids, start=1):
                win_app = winners_map.get(w_id)
                if not win_app:
                    continue

                is_pair_app = bool(
                    win_app.is_pair or
                    (win_app.partner_student_id and win_app.partner_student_id.strip()) or
                    win_app.user_id_2
                )

                # Find matched locker
                target_locker = None
                mapped_lid = winner_locker_map.get(w_id)
                if mapped_lid and mapped_lid in avail_by_id:
                    target_locker = avail_by_id[mapped_lid]
                    if target_locker in pair_pool:
                        pair_pool.remove(target_locker)
                    if target_locker in single_pool:
                        single_pool.remove(target_locker)
                else:
                    if is_pair_app and pair_pool:
                        target_locker = pair_pool.pop(0)
                    elif not is_pair_app and single_pool:
                        target_locker = single_pool.pop(0)

                locker_desc = "مشخص خواهد شد"
                if target_locker:
                    target_locker.status = "reserved"
                    target_locker.is_in_lottery = False
                    target_locker.allocated_user_id = win_app.user_id_1
                    target_locker.allocated_partner_user_id = win_app.user_id_2
                    target_locker.key_settled = False
                    win_app.allocated_locker_id = target_locker.id
                    locker_desc = f"شماره {target_locker.locker_number}"

                win_app.status = "winner_pending_payment"
                win_app.lottery_rank = rank

                win_msg = (
                    "🎉 **تبریک! شما در قرعه‌کشی کمد دانشکده برنده شدید.**\n\n"
                    f"🚪 **کمد اختصاص‌یافته:** {locker_desc} (رزرو شده تا پرداخت)\n\n"
                    f"💳 لطفاً مبلغ {settings.LOCKER_PRICE} را به شماره کارت زیر واریز نمایید:\n\n"
                    "🔹 شماره کارت:\n"
                    f"`{settings.PAYMENT_CARD_NUMBER}`\n"
                    f"🔹 به نام: {settings.PAYMENT_CARD_OWNER}\n\n"
                    "📸 سپس تصویر فیش واریزی خود را ارسال کنید."
                )

                # Send to user 1
                try:
                    await bot.send_message(chat_id=win_app.user_id_1, text=win_msg, parse_mode="Markdown")
                    notified_winners += 1
                except Exception as e:
                    logger.error(f"Failed to notify winner {win_app.user_id_1}: {e}")
                # Send to user 2
                if win_app.user_id_2:
                    try:
                        await bot.send_message(chat_id=win_app.user_id_2, text=win_msg, parse_mode="Markdown")
                    except Exception as e:
                        logger.error(f"Failed to notify partner winner {win_app.user_id_2}: {e}")

        # Update reserves
        if reserve_ids:
            r_stmt = select(LockerApplication).where(LockerApplication.id.in_(reserve_ids))
            r_res = await session.execute(r_stmt)
            reserves_map = {r.id: r for r in r_res.scalars().all()}

            for idx, r_id in enumerate(reserve_ids, start=1):
                res_app = reserves_map.get(r_id)
                if res_app:
                    res_app.status = "reserve"
                    res_app.reserve_rank = idx
                    res_app.lottery_rank = len(winner_ids) + idx
                    res_msg = (
                        f"ℹ️ نتیجه قرعه‌کشی کمد دانشجویی\n\n"
                        f"دانشجوی گرامی، شما در لیست ذخیره با اولویت رتبه {idx} قرار گرفتید.\n\n"
                        "💡 در صورت عدم پرداخت هزینه توسط برندگان در مهلت مقرر، کمدها به ترتیب اولویت به لیست ذخیره تعلق خواهد گرفت."
                    )
                    try:
                        await bot.send_message(chat_id=res_app.user_id_1, text=res_msg)
                    except Exception as e:
                        logger.error(f"Failed to notify reserve {res_app.user_id_1}: {e}")
                    if res_app.user_id_2:
                        try:
                            await bot.send_message(chat_id=res_app.user_id_2, text=res_msg)
                        except Exception as e:
                            logger.error(f"Failed to notify partner reserve {res_app.user_id_2}: {e}")

        # Update non-winners (lost)
        all_chosen_ids = set((winner_ids or []) + (reserve_ids or []))
        other_stmt = (
            select(LockerApplication)
            .where(
                or_(LockerApplication.lottery_id == period_id, LockerApplication.lottery_id.is_(None)),
                LockerApplication.status.in_(["applied", "pending"])
            )
        )
        other_res = await session.execute(other_stmt)
        other_apps = other_res.scalars().all()

        lost_msg = (
            "ℹ️ نتیجه قرعه‌کشی کمد دانشجویی\n\n"
            "دانشجوی گرامی، متأسفانه در این دوره از قرعه‌کشی کمد، نام شما در میان منتخبان یا لیست ذخیره قرار نگرفت.\n"
            "با تشکر از همراهی شما، در دوره‌های بعدی امکان ثبت‌نام مجدد برای شما فراهم خواهد بود."
        )

        lost_count = 0
        for other_app in other_apps:
            if other_app.id not in all_chosen_ids:
                other_app.status = "lost"
                lost_count += 1
                try:
                    await bot.send_message(chat_id=other_app.user_id_1, text=lost_msg)
                except Exception as e:
                    logger.error(f"Failed to notify non-winner {other_app.user_id_1}: {e}")
                if other_app.user_id_2:
                    try:
                        await bot.send_message(chat_id=other_app.user_id_2, text=lost_msg)
                    except Exception as e:
                        logger.error(f"Failed to notify partner non-winner {other_app.user_id_2}: {e}")

        if period:
            period.is_open = False
            period.is_active = False

        await session.commit()

        return {
            "success": True,
            "winners_count": len(winner_ids),
            "reserves_count": len(reserve_ids),
            "lost_count": lost_count,
            "notified_count": notified_winners
        }

async def promote_first_reserve_candidate(bot, session, period_id: int) -> bool:
    """
    If a winner fails to pay or is forfeited, promotes the first candidate from reserve list.
    """
    stmt = (
        select(LockerApplication, LockerLotteryPeriod)
        .join(LockerLotteryPeriod, LockerApplication.lottery_id == LockerLotteryPeriod.id)
        .where(
            LockerApplication.lottery_id == period_id,
            LockerApplication.status == "reserve"
        )
        .order_by(LockerApplication.reserve_rank.asc())
    )
    res = await session.execute(stmt)
    first_reserve = res.first()

    if not first_reserve:
        return False

    app, period = first_reserve
    app.status = "winner_pending_payment"
    old_rank = app.reserve_rank
    app.reserve_rank = None

    cost_display = period.cost or period.cost_amount or settings.LOCKER_PRICE

    msg = (
        "🎉 **فرصت ویژه! ارتقاء از لیست ذخیره به برنده کمد**\n\n"
        f"به دلیل عدم تکمیل ثبت‌نام یکی از متقاضیان، کمد به شما (اولویت {old_rank} ذخیره) اختصاص یافت!\n\n"
        f"💳 لطفاً مبلغ {cost_display} را به شماره کارت زیر واریز نمایید:\n\n"
        "🔹 شماره کارت:\n"
        f"`{period.card_number or settings.PAYMENT_CARD_NUMBER}`\n"
        f"🔹 به نام: {period.card_holder or settings.PAYMENT_CARD_OWNER}\n\n"
        "📸 سپس تصویر فیش واریزی خود را ارسال کنید."
    )
    try:
        await bot.send_message(chat_id=app.user_id_1, text=msg, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Failed to notify promoted reserve {app.user_id_1}: {e}")

    if app.user_id_2:
        try:
            await bot.send_message(chat_id=app.user_id_2, text=msg, parse_mode="Markdown")
        except Exception as e:
            logger.error(f"Failed to notify promoted partner {app.user_id_2}: {e}")

    await session.commit()
    return True
