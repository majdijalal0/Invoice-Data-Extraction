"""Shared normalization for text, dates and amounts.

Used by the evaluation scripts (so formatting differences don't count as errors)
and, optionally, by the pipeline (canonical_entities) so the Excel export gets
DD/MM/YYYY dates and plain 2-decimal amounts.

Dates understood: 05/03/2026, 5.3.26, 5 mars 2026, 1er mars 2026, 26 février 2026,
5 déc. 2025, 12-Jan-2020, Nov 3, 2026, November 3rd 2026. Numeric dates are read day first.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

# 3-letter English abbreviations (kept under this name: other scripts may import it)
MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}

# Exact names and abbreviations, accent-folded and upper-case. French first, then the
# English forms that the 3-letter prefix rule below would not catch.
# "JUI" is deliberately absent: it can be juin or juillet, so it is never guessed.
_MONTH_NAMES = {
    "JANVIER": 1, "JANV": 1,
    "FEVRIER": 2, "FEVR": 2, "FEV": 2,
    "MARS": 3,
    "AVRIL": 4, "AVR": 4,
    "MAI": 5,
    "JUIN": 6,
    "JUILLET": 7, "JUIL": 7,
    "AOUT": 8, "AOU": 8,
    "SEPTEMBRE": 9, "SEPT": 9,
    "OCTOBRE": 10,
    "NOVEMBRE": 11,
    "DECEMBRE": 12,
    "JUNE": 6, "JULY": 7,
}

_PUNCT = re.compile(r"[^\w\s]|_", re.UNICODE)
_NUMERIC_DATE = re.compile(r"(?<!\d)(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})(?!\d)")
# 5 mars 2026 / 1er mars 2026 / 26 février 2026 / 5 déc. 2025 / 12-Jan-2020
_NAMED_DATE = re.compile(
    r"(?<!\d)(\d{1,2})(?:er|ER)?\s*[/.\- ]\s*([^\W\d_]{3,12})\.?\s*[/.\-, ]\s*(\d{4}|\d{2})(?!\d)")
# Nov 3, 2026 / November 3rd 2026
_MONTH_FIRST_DATE = re.compile(
    r"(?<![^\W\d_])([^\W\d_]{3,12})\.?\s*(\d{1,2})(?:st|nd|rd|th)?\s*,?\s*(\d{4})(?!\d)", re.I)
_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?")


def fold(s) -> str:
    """Remove accents: 'Société' -> 'Societe'."""
    return "".join(c for c in unicodedata.normalize("NFD", str(s or ""))
                   if unicodedata.category(c) != "Mn")


def normalize_text(s) -> str:
    """Accent-folded, upper-case, punctuation -> space, collapsed whitespace
    ('7/4,KAWASAN' == '7/4, Kawasan', 'Société' == 'SOCIETE')."""
    s = _PUNCT.sub(" ", fold(s).upper())
    return " ".join(s.split())


def month_number(word) -> int | None:
    """Month number of an English or French month name/abbreviation, else None."""
    w = fold(word).upper().rstrip(".")
    return _MONTH_NAMES.get(w) or MONTHS.get(w[:3])


def _build_date(d: int, m: int, y: int) -> str | None:
    if y < 100:
        y += 2000
    try:
        date(y, m, d)
    except ValueError:
        return None
    return f"{d:02d}/{m:02d}/{y}"


def iter_dates(text) -> list[tuple[int, int, str]]:
    """Complete dates in `text` as (start, end, 'DD/MM/YYYY'), in order of appearance,
    without overlaps."""
    text = str(text or "")
    found = []
    for m in _NUMERIC_DATE.finditer(text):
        c = _build_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if c:
            found.append((m.start(), m.end(), c))
    for m in _NAMED_DATE.finditer(text):
        month = month_number(m.group(2))
        if month:
            c = _build_date(int(m.group(1)), month, int(m.group(3)))
            if c:
                found.append((m.start(), m.end(), c))
    for m in _MONTH_FIRST_DATE.finditer(text):
        month = month_number(m.group(1))
        if month:
            c = _build_date(int(m.group(2)), month, int(m.group(3)))
            if c:
                found.append((m.start(), m.end(), c))
    found.sort()
    out, last_end = [], -1
    for s, e, c in found:
        if s >= last_end:
            out.append((s, e, c))
            last_end = e
    return out


def find_dates(text) -> list[str]:
    """All dates in `text` as DD/MM/YYYY, in order of appearance."""
    return [c for _, _, c in iter_dates(text)]


def normalize_date(s) -> str | None:
    """First complete date in `s` as DD/MM/YYYY, or None for partial or missing dates."""
    dates = find_dates(s)
    return dates[0] if dates else None


def normalize_amount(s) -> str | None:
    """'RM3.00' / '$8.20' / '12,50' -> '3.00' / '8.20' / '12.50'; None if no number."""
    s = str(s or "")
    if "." not in s:
        s = re.sub(r"(\d),(\d{2})(?!\d)", r"\1.\2", s)
    m = _AMOUNT.search(s)
    if not m:
        return None
    try:
        return f"{float(m.group().replace(',', '')):.2f}"
    except ValueError:
        return None


def canonical_entities(entities: dict) -> dict:
    """Copy of the extractor output with date as DD/MM/YYYY and total as a plain 2-decimal
    amount. Values that can't be parsed (partial dates, no number) are left as they are."""
    out = dict(entities)
    if out.get("date"):
        out["date"] = normalize_date(out["date"]) or out["date"]
    if out.get("total"):
        out["total"] = normalize_amount(out["total"]) or out["total"]
    return out