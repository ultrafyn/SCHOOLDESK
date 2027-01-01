"""Format A parser — one-subject CA workbook per form master.

A Format A workbook contains **one or more sheets**, each formatted as a
single-subject CA score sheet. In the school's real workflow, the exam
officer consolidates the form masters' per-subject workbooks into a single
``.xlsx`` with one sheet per subject (e.g. `PRIMARY 5.xlsx` ships with
7 sheets — English, Mathematics, Basic Science, PVS, Religion, National
Values, CCA). Each sheet is a complete Format A document and is parsed
into its own `ParsedRow`. The class name, term, and session may be filled
in on every sheet, or only on the first sheet, or nowhere — the parser
takes whatever the per-sheet header says.

Per-sheet layout (1-indexed):
    row 1 [merged A:L] school name
    row 2 [merged A:L] "CONTINUOUS ASSESSMENT SCORE SHEET" (or similar)
    row 3 merged ranges holding SUBJECT / CLASS / TERM / SESSION
    row 4 column headers
    row 5+ per-student data

We accept the workbook's values for the four metadata fields when present.
When the workbook header is blank (a fresh template the form master hasn't
filled in), we return empty strings and the caller is responsible for
filling them — either from the imported_by / next-confirm step or from the
School singleton.
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path
from typing import Optional

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

from .common import (
    ParseError,
    ParsedFile,
    ParsedRow,
    ScoreCell,
    StudentScores,
)


_SESSION_RE = re.compile(r"(\d{4})/(\d{4})")


def parse(
    path,
    *,
    term: Optional[str] = None,
    academic_year: Optional[str] = None,
) -> ParsedFile:
    """Parse a Format A workbook. Returns one ParsedRow per sheet.

    Each sheet is parsed independently. The per-sheet SUBJECT: header
    names the subject for that sheet's scores. A sheet without a SUBJECT:
    header contributes an empty row (validation will flag it).
    """
    wb = load_workbook(path, data_only=True, read_only=False)
    try:
        result = ParsedFile(rows=[], raw_filename=str(Path(path).name))

        for ws in wb.worksheets:
            _parse_sheet(
                ws, result,
                fallback_term=term,
                fallback_academic_year=academic_year,
                raw_filename=str(Path(path).name),
            )

        return result
    finally:
        wb.close()


def _parse_sheet(
    ws,
    result: ParsedFile,
    *,
    fallback_term: Optional[str],
    fallback_academic_year: Optional[str],
    raw_filename: str,
) -> None:
    """Parse a single Format A sheet into a new ParsedRow appended to result."""
    subject_name = _extract_label_after(ws, "SUBJECT:", prefer_row=3) or ""
    class_name = _extract_label_after(ws, "CLASS:", prefer_row=3) or ""
    wb_term = _extract_label_after(ws, "TERM:", prefer_row=3) or ""
    wb_session = _extract_label_after(ws, "SESSION:", prefer_row=3) or ""

    # If the workbook had a real session, normalise it
    sheet_academic_year = _normalise_session(wb_session) or fallback_academic_year or ""
    # If a session wasn't found, the term-digit may still be in TERM: header
    sheet_term = _normalise_term(wb_term) or fallback_term or ""

    row = ParsedRow(
        class_name=class_name.strip(),
        students=[],
        term=sheet_term,
        academic_year=sheet_academic_year,
        source="a",
        sheet=ws.title,
        raw_filename=raw_filename,
    )
    result.rows.append(row)

    column_map, legacy_layout = _detect_score_column_layout(ws)
    if legacy_layout:
        cw_hi = _score_hi_from_header(ws, col=column_map["classwork"], default_hi=10.0)
        hw_hi = _score_hi_from_header(ws, col=column_map["homework"], default_hi=10.0)
        fa_hi = _score_hi_from_header(ws, col=column_map["first_assessment"], default_hi=5.0)
        sa_hi = _score_hi_from_header(ws, col=column_map["second_assessment"], default_hi=5.0)
    else:
        cw_hi = 10.0
        hw_hi = 10.0
        fa_hi = 5.0
        sa_hi = 5.0

    # Walk data rows starting at row 5.
    for r in range(5, ws.max_row + 1):
        serial = ws.cell(row=r, column=1).value
        name_cell = ws.cell(row=r, column=2).value
        if name_cell is None or (isinstance(name_cell, str) and not name_cell.strip()):
            # Blank row — silently skip (it's usually padding at the bottom
            # where the form master pre-numbered slots).
            continue
        if isinstance(serial, str) and not serial.strip():
            continue

        try:
            c = _read_score(
                ws,
                r,
                column_map["classwork"],
                _score_label_from_header(ws, column_map["classwork"]),
                lo=0,
                hi=cw_hi,
            )
            d = _read_score(
                ws,
                r,
                column_map["homework"],
                _score_label_from_header(ws, column_map["homework"]),
                lo=0,
                hi=hw_hi,
            )
            e = _read_score(
                ws,
                r,
                column_map["first_assessment"],
                _score_label_from_header(ws, column_map["first_assessment"]),
                lo=0,
                hi=fa_hi,
            )
            f = _read_score(
                ws,
                r,
                column_map["second_assessment"],
                _score_label_from_header(ws, column_map["second_assessment"]),
                lo=0,
                hi=sa_hi,
            )
            h = _read_score(ws, r, 8, "Exam", lo=0, hi=70)
        except ParseError as pe:
            result.errors.append(pe)
            continue

        # Store each of the four rubric components directly. The parser
        # derives per-column caps from the workbook headers when they are
        # explicit, but defaults ambiguous headers to the model caps
        # (10/10/5/5) so the upload can accept the newer 10/10/5/5 style.
        cw = round(c, 2)
        hw = round(d, 2)
        fa = round(e, 2)
        sa = round(f, 2)
        exam = round(h, 2)

        cell: ScoreCell = (cw, hw, fa, sa, exam)

        student = StudentScores(
            student_name=str(name_cell).strip(),
            scores={subject_name.strip(): cell} if subject_name.strip() else {},
        )
        row.students.append(student)


# ---------------------------------------------------------------------------
def _detect_score_column_layout(ws):
    """Detect the four CA score columns for Format A.

    Legacy layout (sample docs and old templates):
        C=CLASS WORK, D=HOME WORK, E=FIRST ASSESSMENT, F=SECOND ASSESSMENT
    New Primary Five sample layout:
        C=1ST TEST, D=2ND TEST, E=ASSIGNMENT, F=CLASS WORK
    """
    headers = {
        c: str(ws.cell(row=4, column=c).value or "").strip().upper()
        for c in range(3, 7)
    }
    has_homework = any("HOME WORK" in h or "HOMEWORK" in h for h in headers.values())
    has_assignment = any("ASSIGNMENT" in h for h in headers.values())
    has_1st_test = any("1ST TEST" in h or "FIRST TEST" in h for h in headers.values())
    has_2nd_test = any("2ND TEST" in h or "SECOND TEST" in h for h in headers.values())

    if has_homework:
        return {
            "classwork": 3,
            "homework": 4,
            "first_assessment": 5,
            "second_assessment": 6,
        }, True

    if has_assignment and has_1st_test and has_2nd_test:
        mapping = {}
        for col, label in headers.items():
            if "1ST TEST" in label or "FIRST TEST" in label:
                mapping["classwork"] = col
            elif "2ND TEST" in label or "SECOND TEST" in label:
                mapping["homework"] = col
            elif "ASSIGNMENT" in label:
                mapping["first_assessment"] = col
            elif "CLASS WORK" in label:
                mapping["second_assessment"] = col
        missing = [role for role in ["classwork", "homework", "first_assessment", "second_assessment"] if role not in mapping]
        for col in range(3, 7):
            if col not in mapping.values() and missing:
                mapping[missing.pop(0)] = col
        return mapping, False

    return {
        "classwork": 3,
        "homework": 4,
        "first_assessment": 5,
        "second_assessment": 6,
    }, True


# ---------------------------------------------------------------------------
def _score_label_from_header(ws, col: int) -> str:
    header = ws.cell(row=4, column=col).value
    if isinstance(header, str) and header.strip():
        return header.strip()
    return f"Column {col}"


def _extract_label_after(ws, label: str, *, prefer_row: int) -> str:
    """Find the text after `label:` (case-insensitive) in any merged range
    that contains row 3, or fall back to the row directly.
    """
    label = label.strip().lower()
    # Build a set of (row, col) cells that are top-left of any merged range.
    merged_topleft: set = set()
    for rng in ws.merged_cells.ranges:
        merged_topleft.add((rng.min_row, rng.min_col))

    # First pass: scan merged ranges that touch prefer_row and that contain
    # the label as their top-left text. Sort left-to-right.
    merged = sorted(ws.merged_cells.ranges, key=lambda r: (r.min_row, r.min_col))
    for rng in merged:
        if prefer_row < rng.min_row or prefer_row > rng.max_row:
            continue
        top_left = ws.cell(row=rng.min_row, column=rng.min_col)
        if isinstance(top_left, MergedCell):
            continue
        if isinstance(top_left.value, str) and label in top_left.value.lower():
            raw = top_left.value
            lower = raw.lower()
            idx = lower.find(label.replace(":", ""))
            if idx == -1:
                continue
            after = raw[idx + len(label.replace(":", "")):].lstrip(": ").strip()
            if not after:
                # Try the cell immediately to the right of this merged range.
                next_col = rng.max_col + 1
                # Skip if next column is itself the top-left of another merged
                # range — that means the next label sits there, not our value.
                if (prefer_row, next_col) in merged_topleft:
                    return ""
                next_cell = ws.cell(row=prefer_row, column=next_col)
                if isinstance(next_cell, MergedCell):
                    return ""
                if next_cell.value is None:
                    return ""
                # If the neighbour looks like another label (e.g. "SESSION: ...")
                # then this merged range had no value filled in.
                if isinstance(next_cell.value, str) and re.match(
                    r"^[A-Za-z][A-Za-z _]*:", next_cell.value
                ):
                    return ""
                return str(next_cell.value).strip()
            return after
    # Second pass: scan every cell on prefer_row for the label.
    for col in range(1, ws.max_column + 1):
        v = ws.cell(row=prefer_row, column=col).value
        if isinstance(v, str) and label in v.lower():
            lower = v.lower()
            idx = lower.rfind(label.replace(":", ""))
            after = v[idx + len(label.replace(":", "")):].lstrip(": ").strip()
            return after
    return ""


def _score_hi_from_header(ws, col: int, *, default_hi: float) -> float:
    """Derive the upper bound for a score column from the row-4 header."""
    header = ws.cell(row=4, column=col).value
    if not isinstance(header, str):
        return default_hi
    header = header.strip().upper()
    if not header:
        return default_hi

    if "CLASS WORK" in header or "HOME WORK" in header:
        if "10" in header:
            return 10.0
        if "5" in header:
            return 5.0
        return default_hi

    if "FIRST ASSESSMENT" in header or "SECOND ASSESSMENT" in header:
        if "5" in header:
            return 5.0
        if "10" in header:
            return 10.0
        return default_hi

    candidates = [int(n) for n in re.findall(r"\d+", header) if n in {"5", "10"}]
    if candidates:
        return float(candidates[-1])
    return default_hi


def _normalise_session(s: str) -> Optional[str]:
    if not s:
        return None
    m = _SESSION_RE.search(s)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    return None


_TERM_RE = re.compile(r"\b(\d)\b")


def _normalise_term(s: str) -> Optional[str]:
    if not s:
        return None
    m = _TERM_RE.search(s)
    return m.group(1) if m else None


def _read_score(ws, row: int, col: int, label: str, *, lo: float, hi: float) -> float:
    """Read a score cell at (row, col). Return float or raise ParseError.

    None / blank -> 0.0
    number       -> float, validated in [lo, hi]
    text         -> raise ParseError with (row, col, label).
    """
    cell = ws.cell(row=row, column=col)
    v = cell.value
    if v is None:
        return 0.0
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if v < lo or v > hi:
            raise ParseError(
                row=row, column=col,
                message=f"{label} out of range [{lo}, {hi}], got {v}",
            )
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return 0.0
        try:
            f = float(s)
        except ValueError:
            raise ParseError(
                row=row, column=col,
                message=f"{label} expected number, got text {v!r}",
            ) from None
        if f < lo or f > hi:
            raise ParseError(
                row=row, column=col,
                message=f"{label} out of range [{lo}, {hi}], got {f}",
            )
        return f
    raise ParseError(
        row=row, column=col,
        message=f"{label} unrecognised cell type {type(v).__name__}",
    )
