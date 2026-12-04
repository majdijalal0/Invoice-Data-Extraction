"""In-memory XLSX export for reviewed invoice rows.

The ML base image's ``main.py`` contains a CLI-oriented ``write_excel`` that
writes seven columns to a filesystem path. The API needs eight columns, edited
values, and an in-memory response, so this small application-specific helper
lives outside ``src/`` and leaves the pipeline untouched.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from math import isfinite
from typing import Any, Mapping, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADERS = (
    "file",
    "page",
    "company",
    "date",
    "address",
    "total",
    "currency",
    "review",
)

DATE_FORMAT = "DD/MM/YYYY"
TOTAL_FORMAT = "0.00"
REVIEW_FILL_COLOR = "FFF2CC"
HEADER_FILL_COLOR = "25251F"
FIELD_NAMES = ("company", "date", "address", "total")
TEXT_COLUMNS = (1, 3, 5, 7, 8)
COLUMN_WIDTHS = {
    "file": 28,
    "page": 6,
    "company": 32,
    "date": 12,
    "address": 50,
    "total": 12,
    "currency": 10,
    "review": 36,
}


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _page_value(value: Any) -> int | str | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        text = _text(value)
        return text or None


def _date_value(text: str) -> tuple[date | str | None, bool]:
    if not text:
        return None, False
    try:
        return datetime.strptime(text, "%d/%m/%Y").date(), True
    except ValueError:
        return text, False


def _total_value(text: str) -> tuple[float | str | None, bool]:
    if not text:
        return None, False

    normalized = text.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(normalized)
    except InvalidOperation:
        return text, False

    if not amount.is_finite():
        return text, False

    result = float(amount)
    if not isfinite(result):
        return text, False
    return result, True


def _is_recomputed_signal(part: str) -> bool:
    lowered = part.lower()
    return (
        lowered.startswith("missing:")
        or lowered.startswith("invalid date")
        or lowered.startswith("invalid total")
    )


def _review_value(
    provided: str,
    missing: Sequence[str],
    date_invalid: bool,
    total_invalid: bool,
) -> str | None:
    # Keep page errors, but recompute field signals from the current values so
    # a stale frontend review string can never contradict the exported cells.
    parts: list[str] = []
    for raw in provided.split(";"):
        part = raw.strip()
        if part and not _is_recomputed_signal(part) and part not in parts:
            parts.append(part)

    if missing:
        parts.append("missing: " + ", ".join(missing))
    if date_invalid:
        parts.append("invalid date")
    if total_invalid:
        parts.append("invalid total")

    return "; ".join(parts) if parts else None


def _row_cells(row: Mapping[str, Any]) -> tuple[list[Any], bool, bool, str | None]:
    date_text = _text(row.get("date"))
    total_text = _text(row.get("total"))
    date_value, date_is_date = _date_value(date_text)
    total_value, total_is_number = _total_value(total_text)

    missing = [name for name in FIELD_NAMES if not _text(row.get(name))]
    review = _review_value(
        _text(row.get("review")),
        missing,
        bool(date_text) and not date_is_date,
        bool(total_text) and not total_is_number,
    )

    cells = [
        _text(row.get("file")),
        _page_value(row.get("page")),
        _text(row.get("company")) or None,
        date_value,
        _text(row.get("address")) or None,
        total_value,
        _text(row.get("currency")) or None,
        review,
    ]
    return cells, date_is_date, total_is_number, review


def build_xlsx(rows: Sequence[Mapping[str, Any]]) -> bytes:
    """Build an in-memory workbook from edited ledger rows."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "invoices"
    worksheet.append(list(HEADERS))

    header_fill = PatternFill("solid", start_color=f"FF{HEADER_FILL_COLOR}")
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    worksheet.row_dimensions[1].height = 22
    worksheet.freeze_panes = "A2"

    review_fill = PatternFill("solid", start_color=f"FF{REVIEW_FILL_COLOR}")

    for row in rows:
        cells, date_is_date, total_is_number, review = _row_cells(row)
        worksheet.append(cells)
        row_index = worksheet.max_row

        if date_is_date:
            worksheet.cell(row=row_index, column=4).number_format = DATE_FORMAT
        if total_is_number:
            worksheet.cell(row=row_index, column=6).number_format = TOTAL_FORMAT

        # Invoice data is untrusted. Force text columns to string cells so a
        # value starting with "=" is never written as an executable formula.
        for column in TEXT_COLUMNS:
            cell = worksheet.cell(row=row_index, column=column)
            if isinstance(cell.value, str):
                cell.data_type = "s"

        worksheet.cell(row=row_index, column=2).alignment = Alignment(
            horizontal="right"
        )
        worksheet.cell(row=row_index, column=4).alignment = Alignment(
            horizontal="center"
        )
        worksheet.cell(row=row_index, column=6).alignment = Alignment(
            horizontal="right"
        )
        worksheet.cell(row=row_index, column=7).alignment = Alignment(
            horizontal="center"
        )
        worksheet.cell(row=row_index, column=8).alignment = Alignment(
            vertical="top", wrap_text=True
        )

        if review:
            for column in range(1, len(HEADERS) + 1):
                worksheet.cell(row=row_index, column=column).fill = review_fill

    for index, name in enumerate(HEADERS, start=1):
        worksheet.column_dimensions[get_column_letter(index)].width = COLUMN_WIDTHS[
            name
        ]

    worksheet.auto_filter.ref = (
        f"A1:{get_column_letter(len(HEADERS))}{worksheet.max_row}"
    )

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
