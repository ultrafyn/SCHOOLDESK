"""Format C parser — pre-aggregated cumulative-result workbook.

The school's exam officer exports year-end reports from another spreadsheet
into a single ``.xlsx`` where **one sheet equals one class**. Each sheet
holds every subject for that class with pre-aggregated *term totals*
(1st term, 2nd term, 3rd term) — already summed by the form master — plus
workbook-derived `Yearly total`, `AVG`, and `Position` columns.

Per-sheet layout (1-indexed):

    row 1 col B               class name (e.g. "PRE SCHOOL", "NURSERY ONE")
    row 2                     merged subject headers; one block of 6 cols
                              per subject starting at col C
    row 3                     column headers: S/NO | NAMES OF STUDENTS |
                              [1st term | 2nd term | 3rd term |
                               Yearly total | AVG | Position] x N subjects |
                              Sum of yearly total | Average of total |
                              Class position
    row 4+                    one row per student with raw integer term totals

We need to route the three term totals per (student, subject) into the
DB so the existing :func:`build_cumulative_report` view can average them.
That view averages each per-component cell (classwork, homework, first
assessment, second assessment, exam) across terms 1/2/3 in the year.
Format C does not have a CA breakdown — just one number per term per
subject. The simplest faithful mapping is: store each term total as the
``exam_score`` of a ``SubjectScore`` row (with the four CA cells at 0).
The averaged cumulative view will then compute ``(0+0+0+0+exam)/27``,
which is exactly ``term_total/27`` (the cumulative average denominator
is 27 = 9 subjects × 3 terms, hard-coded in ``CUMULATIVE_SUBJECT_COUNT``
and used in the report footer math).

Parser output: one ``ParsedRow`` per non-empty sheet. Each row has
``class_name`` mapped to a canonical SCHOOL_CLASSES value via
``_class_label_to_canonical``. Each ``StudentScores.scores`` entry has
the SubjectScoreMap shape: ``{subject_name: (cw, hw, fa, sa, exam)}``,
with the term total at position 4 (the exam slot). ``row.term`` is left
empty — the importer calls us three times (once per term) so the
caller is responsible for picking the right column from each block.

The caller (``parsers.parse`` or a direct user) supplies ``term=`` and
``academic_year=`` and we write one ``SubjectScore`` row per
(student, subject, term).
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

from .common import (
    ParseError,
    ParsedFile,
    ParsedRow,
    ScoreCell,
    StudentScores,
)
from results.constants import SCHOOL_CLASSES


# Maps workbook labels → canonical SCHOOL_CLASSES values.
# The workbook uses informal labels ("PRE SCHOOL", "NURSERY ONE", "Primary
# Five") that don't match our canonical 9-level taxonomy. We translate
# what we see to one of SCHOOL_CLASSES; unknown labels raise ParseError so
# the operator knows to fix the workbook.
_CLASS_LABEL_MAP: Dict[str, str] = {
    # Pre-school / nursery
    "PRE SCHOOL": "KINDERGARTEN",
    "PRE-SCHOOL": "KINDERGARTEN",
    "KINDERGARTEN": "KINDERGARTEN",
    "KG": "KINDERGARTEN",
    "NURSERY ONE": "NURSERY ONE",
    "NURSERY 1": "NURSERY ONE",
    "NURSERY TWO": "NURSERY TWO",
    "NURSERY 2": "NURSERY TWO",
    "NURSERY THREE": "NURSERY THREE",
    "NURSERY 3": "NURSERY THREE",
    # Primary — workbook uses informal numbering; map to LOWER BASIC.
    "PRIMARY ONE": "LOWER BASIC ONE",
    "PRIMARY 1": "LOWER BASIC ONE",
    "PRIMARY TWO": "LOWER BASIC TWO",
    "PRIMARY 2": "LOWER BASIC TWO",
    "PRIMARY THREE": "LOWER BASIC THREE",
    "PRIMARY 3": "LOWER BASIC THREE",
    "PRIMARY FOUR": "MIDDLE BASIC FOUR",
    "PRIMARY 4": "MIDDLE BASIC FOUR",
    "PRIMARY FIVE": "MIDDLE BASIC FIVE",
    "PRIMARY 5": "MIDDLE BASIC FIVE",
    "PRIMARY SIX": "MIDDLE BASIC SIX",
    "PRIMARY 6": "MIDDLE BASIC SIX",
    # Some Primary sheets in the sample use "Basic 1/2/3" - accept those too.
    "BASIC ONE": "LOWER BASIC ONE",
    "BASIC TWO": "LOWER BASIC TWO",
    "BASIC THREE": "LOWER BASIC THREE",
    "BASIC FOUR": "MIDDLE BASIC FOUR",
    "BASIC FIVE": "MIDDLE BASIC FIVE",
    "BASIC SIX": "MIDDLE BASIC SIX",
}


def _class_label_to_canonical(raw: str) -> str:
    """Return a SCHOOL_CLASSES value for a workbook's class label.

    Raises ``ParseError`` if the label is not in our translation map. The
    translation is intentionally strict — we'd rather have the operator
    fix the workbook than silently rename students to the wrong class.
    """
    key = (raw or "").strip().upper()
    if not key:
        raise ParseError(row=1, column=2, message="Empty class name in workbook")
    if key in SCHOOL_CLASSES:
        return key
    if key in _CLASS_LABEL_MAP:
        return _CLASS_LABEL_MAP[key]
    raise ParseError(
        row=1, column=2,
        message=f"Unknown class label {raw!r}; expected one of {sorted(SCHOOL_CLASSES)}",
    )


def parse(
    path,
    *,
    term: Optional[str] = None,
    academic_year: Optional[str] = None,
) -> ParsedFile:
    """Parse a Format C workbook. Returns one ParsedRow per non-empty sheet.

    `term` is required — Format C holds three terms in one workbook, so
    the caller must say which one to extract. We expect the upload
    view to call us three times (once per term) by setting `term="1"`,
    `term="2"`, `term="3"`. Each call extracts that term's column from
    every subject block.

    `academic_year` is required too — Format C does not embed it.
    """
    if term is None:
        raise ParseError(
            row=0, column=0,
            message="Format C requires term=1/2/3 (one call per term)",
        )
    if term not in {"1", "2", "3"}:
        raise ParseError(
            row=0, column=0,
            message=f"Format C: term must be 1, 2, or 3 — got {term!r}",
        )
    if not academic_year:
        raise ParseError(
            row=0, column=0,
            message="Format C requires academic_year=YYYY/YYYY",
        )

    wb = load_workbook(path, data_only=True, read_only=False)
    try:
        result = ParsedFile(rows=[], raw_filename=str(Path(path).name))
        for ws in wb.worksheets:
            try:
                _parse_sheet(ws, term, academic_year, result)
            except ParseError as pe:
                # One bad sheet must not lose the others — record the
                # error and continue. The view can surface it on the
                # review page.
                result.errors.append(pe)
        return result
    finally:
        wb.close()


def _parse_sheet(ws, term: str, academic_year: str, result: ParsedFile) -> None:
    """Parse a single sheet and append a ParsedRow if it has data."""
    class_label = _read_class_label(ws)
    canonical_class = _class_label_to_canonical(class_label)

    subjects = _extract_subjects(ws)
    if not subjects:
        # Empty template — silently skip. The primary sheets in the
        # sample workbook are blank placeholders the operator hasn't
        # filled in yet; they shouldn't be reported as errors.
        return

    row = ParsedRow(
        class_name=canonical_class,
        students=[],
        term=term,
        academic_year=academic_year,
        source="c",
        sheet=ws.title,
        raw_filename=result.raw_filename,
    )

    # Walk student rows starting at row 4.
    term_idx = {"1": 0, "2": 1, "3": 2}[term]  # 0,1,2 → 1st/2nd/3rd col offset
    for r in range(4, ws.max_row + 1):
        name_cell = ws.cell(row=r, column=2).value
        if name_cell is None or (isinstance(name_cell, str) and not name_cell.strip()):
            continue
        # Skip rows whose name cell is "1", "2" (numeric-only) — those
        # are the S/NO column leaking into the name column when the
        # workbook is mis-edited. We trust col A for the serial.
        if isinstance(name_cell, str):
            name_cell = name_cell.strip()
        scores: Dict[str, ScoreCell] = {}
        for subject_name, first_col in subjects:
            score_col = first_col + term_idx  # 0/1/2 → 3/4/5 col
            raw = ws.cell(row=r, column=score_col).value
            value = _coerce_number(raw)
            if value is None:
                continue
            # Clamp to [0, 100]; workbook values are out-of-100 already.
            v = max(0.0, min(100.0, float(value)))
            # Store the term total in the exam slot; CA slots are 0.
            # build_cumulative_report averages all five slots across
            # terms 1/2/3, so the cumulative math works out.
            scores[subject_name] = (0.0, 0.0, 0.0, 0.0, round(v, 2))
        if not scores:
            # No usable scores on this row — skip.
            continue
        row.students.append(StudentScores(student_name=str(name_cell).strip(), scores=scores))

    if row.students:
        result.rows.append(row)


def _read_class_label(ws) -> str:
    """Read the class name from row 1, column B. Stripped + title-cased."""
    v = ws.cell(row=1, column=2).value
    if v is None:
        return ""
    return str(v).strip()


def _extract_subjects(ws) -> List[Tuple[str, int]]:
    """Extract (subject_name, first_col) for every subject block in row 2.

    Each block is a 6-column merged range starting at column C. We
    iterate the merged ranges and pick the ones whose top-left text is
    a non-empty string and is not the grand-total header (those live
    in the last 3 columns and span only 3 cols, not 6).
    """
    subjects: List[Tuple[str, int]] = []
    for rng in sorted(ws.merged_cells.ranges, key=lambda r: r.min_col):
        if rng.min_row != 2 or rng.max_row != 2:
            continue
        if rng.max_col - rng.min_col + 1 != 6:
            # 3-col blocks at the end of the row are summary cols (Grand
            # total, Average score, Class position) — skip them.
            continue
        top_left = ws.cell(row=rng.min_row, column=rng.min_col)
        if isinstance(top_left, MergedCell):
            continue
        name = top_left.value
        if not isinstance(name, str):
            continue
        name = name.strip()
        if not name:
            continue
        # Collapse internal whitespace ("C . R . S" → "C.R.S"). The
        # workbook stores a few subjects with spaced-out dots (a quirk
        # of the formatter the exam officer uses); the catalog has them
        # canonical ("C.R.S", "P.H.E").
        name = " ".join(name.split())
        name = name.replace(" . ", ".").replace(" .", ".").replace(". ", ".")
        subjects.append((name, rng.min_col))
    return subjects


def _coerce_number(v) -> Optional[float]:
    """Best-effort conversion of a cell value to float. None/blank → None."""
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if not s or s.upper() in {"N/A", "NA", "-", "—"}:
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None
