"""
Excel export service using openpyxl.
Generates RTL formatted Persian spreadsheets of lockers and library book loans.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from database.db import async_session_factory
from database.models import Locker, User, BookLoan, Book, LockerApplication

async def export_lockers_to_excel() -> io.BytesIO:
    """
    Exports all lockers with full details:
    شماره کمد | موقعیت | ظرفیت | وضعیت کمد | نام صاحب(ان) | شماره دانشجویی | وضعیت قرعه‌کشی | صاحب قبلی کمد
    RTL formatted Excel file (.xlsx) with output.seek(0).
    """
    try:
        wb = Workbook()
        ws = wb.active
        ws.title = "گزارش کمدها"
        ws.sheet_view.rightToLeft = True

        # Title Banner
        ws.merge_cells("A1:I1")
        title_cell = ws["A1"]
        title_cell.value = "گزارش جامع وضعیت کمدهای دانشکده مهندسی پزشکی - شورای صنفی"
        title_cell.font = Font(name="Tahoma", size=13, bold=True, color="FFFFFF")
        title_cell.fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
        title_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 32

        headers = [
            "ردیف",
            "شماره کمد",
            "موقعیت",
            "ظرفیت",
            "وضعیت کمد",
            "نام صاحب(ان)",
            "شماره دانشجویی",
            "وضعیت قرعه‌کشی",
            "صاحب قبلی کمد"
        ]

        header_font = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
        center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        right_align = Alignment(horizontal="right", vertical="center")

        thin_border = Border(
            left=Side(style='thin', color='D9D9D9'),
            right=Side(style='thin', color='D9D9D9'),
            top=Side(style='thin', color='D9D9D9'),
            bottom=Side(style='thin', color='D9D9D9')
        )

        ws.append([]) # Row 2 spacer
        ws.row_dimensions[2].height = 8

        for col_idx, header in enumerate(headers, start=1):
            cell = ws.cell(row=3, column=col_idx, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = center_align
            cell.border = thin_border
        ws.row_dimensions[3].height = 26

        async with async_session_factory() as session:
            stmt = (
                select(Locker)
                .options(
                    selectinload(Locker.applications).selectinload(LockerApplication.user),
                    selectinload(Locker.applications).selectinload(LockerApplication.partner_user),
                    selectinload(Locker.allocated_user),
                    selectinload(Locker.allocated_partner)
                )
            )
            res = await session.execute(stmt)
            lockers = list(res.scalars().all())

        # Sort lockers numerically
        lockers.sort(key=lambda l: int(l.locker_number) if str(l.locker_number).isdigit() else 999999)

        status_fa = {
            "available": "آزاد / آماده واگذاری",
            "allocated": "واگذار شده به دانشجو",
            "disabled": "غیرفعال (مسدود)",
            "maintenance": "در دست تعمیر"
        }

        zebra_fill = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")
        allocated_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        disabled_fill = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

        row_num = 4
        for idx, locker in enumerate(lockers, start=1):
            names = []
            sids = []

            # 1. From active DB relationships
            if locker.allocated_user:
                names.append(locker.allocated_user.full_name or "-")
                sids.append(locker.allocated_user.student_id or "-")
            if locker.allocated_partner:
                names.append(locker.allocated_partner.full_name or "-")
                sids.append(locker.allocated_partner.student_id or "-")

            # 2. From approved/active applications
            if not names and locker.applications:
                for app in locker.applications:
                    if app.status in ["allocated", "key_delivered", "winner_pending_payment", "payment_submitted"]:
                        if app.user:
                            names.append(app.user.full_name or "-")
                            sids.append(app.user.student_id or "-")
                        if app.partner_user:
                            names.append(app.partner_user.full_name or "-")
                            sids.append(app.partner_user.student_id or "-")

            # 3. Fallback to current_owner_info from Excel import
            if not names and locker.current_owner_info:
                c_info = locker.current_owner_info.strip()
                subparts = [p.strip() for p in c_info.split(" و ") if p.strip()]
                for p in subparts:
                    if "(" in p and ")" in p:
                        idx_open = p.rfind("(")
                        idx_close = p.rfind(")")
                        u_name = p[:idx_open].strip()
                        u_sid = p[idx_open + 1:idx_close].strip()
                        names.append(u_name or p)
                        if u_sid:
                            sids.append(u_sid)
                    else:
                        names.append(p)

            names_str = " و ".join(names) if names else "-"
            sids_str = " | ".join(sids) if sids else "-"

            # Ensure never empty if current_owner_info exists
            if names_str == "-" and locker.current_owner_info:
                names_str = locker.current_owner_info

            status_text = status_fa.get(locker.status, locker.status) or "-"
            locker_num_str = str(locker.locker_number or "-")
            cap_display = "دونفره" if locker.capacity == 2 else "تک‌نفره"
            loc_str = locker.location or "-"
            lottery_text = "بله (فعال)" if locker.is_in_lottery else "خیر (غیرفعال)"
            prev_owner_str = locker.previous_owner_info if locker.previous_owner_info else "-"

            row_data = [
                idx,
                locker_num_str,
                loc_str,
                cap_display,
                status_text,
                names_str,
                sids_str,
                lottery_text,
                prev_owner_str
            ]

            ws.append(row_data)
            current_row = ws[row_num]
            ws.row_dimensions[row_num].height = 22

            if locker.status == "allocated":
                fill_color = allocated_fill
            elif locker.status == "disabled":
                fill_color = disabled_fill
            elif idx % 2 == 0:
                fill_color = zebra_fill
            else:
                fill_color = PatternFill(fill_type=None)

            for col_i, cell in enumerate(current_row, start=1):
                cell.font = Font(name="Tahoma", size=9)
                cell.border = thin_border
                if fill_color.fill_type:
                    cell.fill = fill_color
                if col_i in [1, 2, 4, 5, 8]:
                    cell.alignment = center_align
                else:
                    cell.alignment = right_align

            row_num += 1

        # Auto-fit columns
        for col_idx in range(1, len(headers) + 1):
            col_letter = get_column_letter(col_idx)
            max_len = 0
            for cell in ws[col_letter]:
                if cell.row > 2 and cell.value:
                    max_len = max(max_len, len(str(cell.value)))
            ws.column_dimensions[col_letter].width = max(max_len + 4, 14)

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        return output
    except Exception as e:
        print(f"Error exporting lockers to excel: {e}")
        raise

async def export_books_to_excel() -> io.BytesIO:
    """
    Exports all book loans to an RTL formatted Excel spreadsheet.
    Columns: شماره دانشجویی | نام و نام خانوادگی | نام کتاب | تاریخ درخواست | تاریخ تحویل | وضعیت.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "گزارش امانات کتاب"
    ws.sheet_view.rightToLeft = True

    # Title Banner
    ws.merge_cells("A1:G1")
    title_cell = ws["A1"]
    title_cell.value = "گزارش جامع امانات و متقاضیان کتاب - شورای صنفی دانشکده مهندسی پزشکی"
    title_cell.font = Font(name="Tahoma", size=13, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 32

    headers = [
        "ردیف",
        "شماره دانشجویی",
        "نام و نام خانوادگی",
        "نام کتاب",
        "تاریخ درخواست",
        "تاریخ تحویل فیزیکی",
        "وضعیت امانت"
    ]

    header_font = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
    center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    right_align = Alignment(horizontal="right", vertical="center")

    thin_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9')
    )

    ws.append([]) # spacer
    ws.row_dimensions[2].height = 8

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = thin_border
    ws.row_dimensions[3].height = 26

    async with async_session_factory() as session:
        stmt = (
            select(BookLoan, Book, User)
            .join(Book, BookLoan.book_id == Book.id)
            .join(User, BookLoan.user_id == User.id)
            .order_by(BookLoan.id.desc())
        )
        res = await session.execute(stmt)
        loans_data = res.all()

    status_fa = {
        "requested": "در انتظار تحویل حضوری (فریز)",
        "frozen": "در انتظار تحویل حضوری (فریز)",
        "handed_over": "تحویل داده شده (امانت فعال)",
        "borrowed": "تحویل داده شده (امانت فعال)",
        "returned": "عودت داده شده (تسویه)",
        "cancelled": "لغو شده",
        "expired_cancelled": "منقضی شده"
    }

    zebra_fill = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")
    active_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")

    row_num = 4
    for idx, (loan, book, user) in enumerate(loans_data, start=1):
        req_date = loan.reserved_at.strftime("%Y/%m/%d") if loan.reserved_at else "—"
        handover_date = loan.handover_confirmed_at.strftime("%Y/%m/%d") if loan.handover_confirmed_at else (
            loan.borrowed_at.strftime("%Y/%m/%d") if loan.borrowed_at else "—"
        )

        row_data = [
            idx,
            user.student_id or "—",
            user.full_name or "—",
            book.title or "—",
            req_date,
            handover_date,
            status_fa.get(loan.status, loan.status)
        ]

        ws.append(row_data)
        current_row = ws[row_num]
        ws.row_dimensions[row_num].height = 22

        fill_color = active_fill if loan.status in ["handed_over", "borrowed"] else (zebra_fill if idx % 2 == 0 else PatternFill(fill_type=None))
        for col_i, cell in enumerate(current_row, start=1):
            cell.font = Font(name="Tahoma", size=9)
            cell.border = thin_border
            if fill_color.fill_type:
                cell.fill = fill_color
            if col_i in [1, 2, 5, 6, 7]:
                cell.alignment = center_align
            else:
                cell.alignment = right_align

        row_num += 1

    # Auto-fit columns
    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for cell in ws[col_letter]:
            if cell.row > 2 and cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max(max_len + 5, 14)

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    return stream
