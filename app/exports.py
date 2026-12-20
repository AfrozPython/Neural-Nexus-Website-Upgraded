"""Excel export generators using openpyxl for Student Enquiries and Manual Downloads."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = "14213D"
BLUE = "2563EB"
LIGHT_BG = "F5F7FA"
BORDER_COLOR = "DCE3EE"

_thin = Side(border_style="thin", color=BORDER_COLOR)
_cell_border = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)


def _style_sheet(
    ws: Any,
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[Any]],
    col_widths: list[int],
) -> None:
    total_cols = len(headers)

    # Banner Title
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    t_cell = ws.cell(row=1, column=1, value=title)
    t_cell.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    t_cell.fill = PatternFill(start_color=NAVY, end_color=NAVY, fill_type="solid")
    t_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    # Subtitle / Export Metadata
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    s_cell = ws.cell(row=2, column=1, value=subtitle)
    s_cell.font = Font(name="Calibri", size=10, italic=True, color=NAVY)
    s_cell.fill = PatternFill(start_color=LIGHT_BG, end_color=LIGHT_BG, fill_type="solid")
    s_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20

    # Header Row
    header_row = 4
    ws.row_dimensions[header_row].height = 24
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=header)
        cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color=BLUE, end_color=BLUE, fill_type="solid")
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = _cell_border

    # Data Rows
    for r_offset, row_vals in enumerate(rows):
        row_num = header_row + 1 + r_offset
        fill_color = "FFFFFF" if r_offset % 2 == 0 else LIGHT_BG
        fill = PatternFill(start_color=fill_color, end_color=fill_color, fill_type="solid")
        ws.row_dimensions[row_num].height = 20
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=row_num, column=c_idx, value=val)
            cell.font = Font(name="Calibri", size=10, color=NAVY)
            cell.fill = fill
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)
            cell.border = _cell_border

    # Column widths
    for idx, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    ws.freeze_panes = f"A{header_row + 1}"
    last_row = max(header_row, header_row + len(rows))
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(total_cols)}{last_row}"
    ws.views.sheetView[0].showGridLines = True


def build_enquiries_excel(enquiries: list[dict[str, Any]]) -> BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Student Enquiries"
    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    headers = [
        "Enquiry ID",
        "Full Name",
        "Mobile Number",
        "Email Address",
        "Course Interested In",
        "City / Location",
        "Educational Qualification",
        "Status",
        "Submission Date & Time",
        "Notes",
    ]
    rows = [
        [
            e.get("enquiry_id", ""),
            e.get("full_name", ""),
            e.get("mobile_number", ""),
            e.get("email", ""),
            e.get("course_interested", ""),
            e.get("city_location", ""),
            e.get("qualification", ""),
            e.get("status", ""),
            e.get("created_at", ""),
            e.get("notes", ""),
        ]
        for e in enquiries
    ]
    widths = [22, 24, 18, 28, 28, 20, 22, 14, 22, 30]
    _style_sheet(
        ws,
        "Neural Nexus AI Institute — Student Enquiries",
        f"Exported on {exported_at} | Total records: {len(enquiries)}",
        headers,
        rows,
        widths,
    )

    out = BytesIO()
    wb.save(out)
    out.seek(0)
    return out


def build_downloads_excel(downloads: list[dict[str, Any]]) -> BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Manual Downloads"
    exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    headers = [
        "Download Record ID",
        "Manual Title",
        "Category",
        "Visitor Name",
        "Mobile Number",
        "Email Address",
        "Download Date & Time",
    ]
    rows = [
        [
            d.get("download_record_id", ""),
            d.get("manual_title_snapshot", ""),
            d.get("category_name_snapshot", ""),
            d.get("visitor_name", ""),
            d.get("mobile_number", ""),
            d.get("email", ""),
            d.get("created_at", ""),
        ]
        for d in downloads
    ]
    widths = [22, 38, 26, 24, 18, 28, 22]
    _style_sheet(
        ws,
        "Neural Nexus AI Institute — Manual Download Records",
        f"Exported on {exported_at} | Total records: {len(downloads)}",
        headers,
        rows,
        widths,
    )

    out = BytesIO()
    wb.save(out)
    out.seek(0)
    return out
