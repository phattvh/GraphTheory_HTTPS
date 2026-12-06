"""Tiện ích tạo file Excel (.xlsx) chuẩn định dạng Times New Roman cho hệ thống HTTPS.

Áp dụng thống nhất cho:
- Xuất sao lưu danh mục (`GET /api/v1/export/{entity}?format=xlsx`)
- Xuất lịch thi toàn trường & lịch thi cá nhân (`GET /api/v1/exams/{id}/export/lich_thi?format=xlsx`)
"""

from __future__ import annotations

import io
from typing import Any, Iterable, Optional, Sequence

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

EXCEL_FONT_FAMILY = "Times New Roman"

_THIN_SIDE = Side(style="thin", color="CBD5E1")
_HEADER_BOTTOM_SIDE = Side(style="medium", color="0F172A")

_CELL_BORDER = Border(
    left=_THIN_SIDE,
    right=_THIN_SIDE,
    top=_THIN_SIDE,
    bottom=_THIN_SIDE,
)
_HEADER_BORDER = Border(
    left=_THIN_SIDE,
    right=_THIN_SIDE,
    top=_THIN_SIDE,
    bottom=_HEADER_BOTTOM_SIDE,
)

_TITLE_FONT = Font(name=EXCEL_FONT_FAMILY, size=14, bold=True, color="1E3A5F")
_SUBTITLE_FONT = Font(name=EXCEL_FONT_FAMILY, size=11, italic=True, color="475569")
_HEADER_FONT = Font(name=EXCEL_FONT_FAMILY, size=12, bold=True, color="FFFFFF")
_DATA_FONT = Font(name=EXCEL_FONT_FAMILY, size=11, bold=False, color="0F172A")

_HEADER_FILL = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
_ZEBRA_FILL = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
_WHITE_FILL = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")

_CENTER_HEADERS = {
    "stt",
    "ma_mon",
    "ma_ky_thi",
    "ma_phong",
    "mssv",
    "lop_sinh_hoat",
    "trang_thai",
    "ngay_bat_dau",
    "ngay_ket_thuc",
    "mã kỳ thi",
    "mã môn",
    "ca thi",
    "ngày thi",
    "giờ bắt đầu",
    "giờ kết thúc",
    "mã phòng",
    "tòa nhà",
    "toa_nha",
}

_RIGHT_HEADERS = {
    "so_tin_chi",
    "thoi_luong_phut",
    "so_ca_moi_ngay",
    "suc_chua",
    "sĩ số phòng",
    "sức chứa",
    "tín chỉ",
    "thời lượng",
}


def _resolve_horizontal_align(
    header_text: str,
    explicit_alignments: Optional[Sequence[str]],
    col_idx: int,
) -> str:
    if explicit_alignments and col_idx < len(explicit_alignments):
        val = explicit_alignments[col_idx]
        if val in ("left", "center", "right"):
            return val
    norm = (header_text or "").strip().lower()
    if norm in _CENTER_HEADERS:
        return "center"
    if norm in _RIGHT_HEADERS:
        return "right"
    return "left"


def build_styled_xlsx_bytes(
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    sheet_title: str = "Sheet1",
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    column_alignments: Optional[Sequence[str]] = None,
    enable_autofilter: bool = True,
) -> bytes:
    """Tạo file .xlsx định dạng đầy đủ với font Times New Roman, căn lề, kẻ khung & auto-fit cột."""
    header_list = list(headers)
    row_list = [list(r) for r in rows]
    col_count = max(1, len(header_list))

    workbook = openpyxl.Workbook()
    try:
        sheet = workbook.active
        safe_sheet_title = (sheet_title or "Sheet1").strip()[:31] or "Sheet1"
        sheet.title = safe_sheet_title

        current_row = 1

        if title:
            sheet.merge_cells(
                start_row=current_row,
                start_column=1,
                end_row=current_row,
                end_column=col_count,
            )
            title_cell = sheet.cell(row=current_row, column=1, value=title)
            title_cell.font = _TITLE_FONT
            title_cell.alignment = Alignment(horizontal="center", vertical="center")
            sheet.row_dimensions[current_row].height = 28
            current_row += 1

        if subtitle:
            sheet.merge_cells(
                start_row=current_row,
                start_column=1,
                end_row=current_row,
                end_column=col_count,
            )
            sub_cell = sheet.cell(row=current_row, column=1, value=subtitle)
            sub_cell.font = _SUBTITLE_FONT
            sub_cell.alignment = Alignment(horizontal="center", vertical="center")
            sheet.row_dimensions[current_row].height = 20
            current_row += 1

        if title or subtitle:
            sheet.row_dimensions[current_row].height = 8
            current_row += 1

        header_row_idx = current_row
        col_widths = [len(str(h or "")) for h in header_list]

        for col_idx, header_text in enumerate(header_list, start=1):
            cell = sheet.cell(row=header_row_idx, column=col_idx, value=header_text)
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            cell.border = _HEADER_BORDER
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )
        sheet.row_dimensions[header_row_idx].height = 26

        col_aligns = [
            _resolve_horizontal_align(header_list[i], column_alignments, i)
            for i in range(len(header_list))
        ]

        for row_offset, row_values in enumerate(row_list):
            excel_row_idx = header_row_idx + 1 + row_offset
            row_fill = _ZEBRA_FILL if row_offset % 2 == 1 else _WHITE_FILL
            for col_idx in range(1, len(header_list) + 1):
                raw_val = row_values[col_idx - 1] if col_idx - 1 < len(row_values) else ""
                cell = sheet.cell(row=excel_row_idx, column=col_idx, value=raw_val)
                cell.font = _DATA_FONT
                cell.fill = row_fill
                cell.border = _CELL_BORDER
                cell.alignment = Alignment(
                    horizontal=col_aligns[col_idx - 1],
                    vertical="center",
                    wrap_text=True,
                )
                text_len = max((len(line) for line in str(raw_val or "").splitlines()), default=0)
                if text_len > col_widths[col_idx - 1]:
                    col_widths[col_idx - 1] = text_len
            sheet.row_dimensions[excel_row_idx].height = 22

        # Căn độ rộng cột tự động (có khoảng đệm để không bị ### hoặc cắt dấu tiếng Việt)
        for col_idx, width in enumerate(col_widths, start=1):
            col_letter = get_column_letter(col_idx)
            clamped = max(8, min(width + 5, 44))
            sheet.column_dimensions[col_letter].width = clamped

        # Cố định dòng tiêu đề & bật AutoFilter
        sheet.freeze_panes = f"A{header_row_idx + 1}"
        if enable_autofilter and header_list:
            last_col = get_column_letter(len(header_list))
            last_row = max(header_row_idx, header_row_idx + len(row_list))
            sheet.auto_filter.ref = f"A{header_row_idx}:{last_col}{last_row}"

        # Cấu hình in ấn ngang gọn gàng trên 1 chiều rộng trang giấy A4
        sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_title_rows = f"{header_row_idx}:{header_row_idx}"

        out_buf = io.BytesIO()
        workbook.save(out_buf)
        return out_buf.getvalue()
    finally:
        workbook.close()


__all__ = ["EXCEL_FONT_FAMILY", "build_styled_xlsx_bytes"]
