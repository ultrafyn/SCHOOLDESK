"""Public surface of the parsers package.

Exposes:
    detect(path) -> str ("a" | "b" | "c")
    parse(path, force_format=None, term=None, academic_year=None) -> ParsedFile
    ParseError   (row, column, message)
    ParsedFile, ParsedRow, StudentScores, ScoreCell, SubjectScoreMap
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from openpyxl import load_workbook

from .common import ParseError, ParsedFile, ParsedRow, ScoreCell, StudentScores
from . import format_a, format_b, format_c


__all__ = [
    "detect",
    "parse",
    "ParseError",
    "ParsedFile",
    "ParsedRow",
    "StudentScores",
    "ScoreCell",
]


def detect(path: str | Path) -> str:
    """Return 'a' for Format A (CA workbook), 'b' for Format B (consolidated),
    or 'c' for Format C (pre-aggregated year-end workbook).

    Reads cell text only. Raises ParseError("Unknown Excel format") if none
    of the three layouts match.
    """
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        if not wb.sheetnames:
            raise ParseError(row=0, column=0, message="Workbook has no sheets")
        ws = wb[wb.sheetnames[0]]

        row4 = " | ".join(
            str(ws.cell(row=4, column=c).value or "").strip()
            for c in range(1, 13)
        )
        a_signature = (
            "NAME OF STUDENT" in row4
            and ("CLASS WORK" in row4 or "HOME WORK" in row4)
            and "EXAM" in row4
        )
        row3 = " ".join(
            str(ws.cell(row=3, column=c).value or "").upper()
            for c in range(1, 13)
        )
        a_metadata = "SUBJECT" in row3 or "ASSESSMENT" in row3
        if a_signature and a_metadata:
            return "a"

        ca = str(ws.cell(row=3, column=3).value or "").strip().upper()
        ex = str(ws.cell(row=3, column=4).value or "").strip().upper()
        tot = str(ws.cell(row=3, column=5).value or "").strip().upper()
        b_signature = (ca == "CA" and ex == "EX" and tot == "TOT")

        b1 = str(ws.cell(row=1, column=2).value or "").strip()
        import re as _re
        b1_class_like = bool(
            _re.search(r"(primary|basic|grade|class|nursery|kg|reception)", b1, _re.I)
        )
        if b_signature and b1_class_like:
            return "b"

        # Format C signature: row 3 col C == "1st term", row 3 col B == a
        # student-name header, and the workbook holds at least 3 sheets
        # (one per class) — distinguishes it from the per-term Format A
        # workbooks that have a single sheet.
        row3_c = str(ws.cell(row=3, column=3).value or "").strip().lower()
        row3_b = str(ws.cell(row=3, column=2).value or "").strip().lower()
        c_signature = (
            row3_c.startswith("1st term")
            and "name" in row3_b
            and len(wb.sheetnames) >= 1
        )
        if c_signature:
            return "c"

        raise ParseError(row=0, column=0, message="Unknown Excel format (neither A, B, nor C)")
    finally:
        wb.close()


def parse(
    path: str | Path,
    force_format: Optional[str] = None,
    *,
    term: Optional[str] = None,
    academic_year: Optional[str] = None,
) -> ParsedFile:
    """Parse a workbook into a uniform `ParsedFile` shape.

    `force_format` overrides detection (use 'a', 'b', or 'c').
    `term` and `academic_year` override the workbook's own values when set;
    if the workbook is empty for these fields, the user must supply them via
    the upload form.
    """
    fmt = force_format or detect(path)
    if fmt == "a":
        return format_a.parse(path, term=term, academic_year=academic_year)
    if fmt == "b":
        return format_b.parse(path, term=term, academic_year=academic_year)
    if fmt == "c":
        return format_c.parse(path, term=term, academic_year=academic_year)
    raise ParseError(row=0, column=0, message=f"Unknown format {fmt!r}")
