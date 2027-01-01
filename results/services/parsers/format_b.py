"""Format B parser — exam-officer consolidated sheet, one per class.

Layout (1-indexed), per sheet:
    row 1: B1 = class name (e.g. "Primary Five")
    row 2: subject names in merged 3-column ranges starting at column C
           (C2:E2 = MATHEMATICS, F2:H2 = ENGLISH, ...) plus right-aligned
           GRAND TOTAL / AVERAGE / POSITION columns at X, Y, Z.
    row 3: per-subject sub-headers CA / EX / TOT
    row 4+: one row per student with serial in A and name in B.
            For each subject block (start, start+1, start+2):
                +0 = CA (0..30)
                +1 = EX (0..70)
                +2 = TOT (ignored)
            X = GRAND TOTAL (ignored), Y = AVERAGE (ignored), Z = POSITION (ignored).

We never trust computed values; only raw CA and EX are imported. Format B
only has a single consolidated CA value (0..30). We split it across the
four rubric components proportionally via `_split_ca`, so the same
end-of-pipeline model stores classwork/homework/1st/2nd for both formats.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import List, Tuple

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

from .common import (
    ParseError,
    ParsedFile,
    ParsedRow,
    ScoreCell,
    StudentScores,
)


# columns where subject block stops being a subject and is administrative
_RIGHTMOST_SUBJECT_END_COL = 22  # column V (inclusive): we never read anything >= col X=24


def parse(path, *, term=None, academic_year=None) -> ParsedFile:
    wb = load_workbook(path, data_only=True, read_only=False)
    result = ParsedFile(
        rows=[],
        raw_filename=str(Path(path).name),
    )
    try:
        for ws in wb.worksheets:
            class_name_cell = ws.cell(row=1, column=2).value
            class_name = str(class_name_cell).strip() if class_name_cell is not None else ""

            subject_blocks = _discover_subject_blocks(ws)
            if not subject_blocks:
                # Sheet without subjects — silently skip, but record a warning
                # so the user knows the file had unparseable sheets.
                result.errors.append(ParseError(
                    row=2, column=0,
                    message=f"No subject blocks found in sheet '{ws.title}'",
                ))
                continue

            row = ParsedRow(
                class_name=class_name,
                students=[],
                term=term or "",
                academic_year=academic_year or "",
                source="b",
                sheet=ws.title,
                raw_filename=str(Path(path).name),
            )

            for r in range(4, ws.max_row + 1):
                # Stop when row has neither a serial nor a name.
                serial = ws.cell(row=r, column=1).value
                name_cell = ws.cell(row=r, column=2).value
                if (serial is None or (isinstance(serial, str) and not serial.strip())) \
                   and not (name_cell and str(name_cell).strip()):
                    continue

                student = StudentScores(student_name=str(name_cell).strip() if name_cell else "")
                if not student.student_name:
                    # Serial without a name — skip.
                    continue

                for subject_name, (ca_col, ex_col, _tot_col) in subject_blocks:
                    try:
                        ca = _read_score(ws, r, ca_col, f"{subject_name} CA", lo=0, hi=30)
                        ex = _read_score(ws, r, ex_col, f"{subject_name} EX", lo=0, hi=70)
                    except ParseError as pe:
                        result.errors.append(pe)
                        continue

                    # Split the consolidated CA (0..30) into the four rubric
                    # components using a best-effort proportional split that
                    # respects the model caps (10/10/5/5). Sum equals the
                    # original CA within ±0.04 rounding.
                    cw, hw, fa, sa = _split_ca(ca)
                    student.scores[subject_name] = (cw, hw, fa, sa, round(ex, 2))

                row.students.append(student)

            result.rows.append(row)
        return result
    finally:
        wb.close()


def _split_ca(ca: float) -> Tuple[float, float, float, float]:
    """Best-effort proportional split of a single 0..30 CA into the four
    rubric components (classwork 10, homework 10, first assessment 5,
    second assessment 5).

    The split weights each component by its target share of the 30-point
    total (10/30 for cw and hw, 5/30 for fa and sa). Each component is
    capped at its target. The sum equals the original CA within ±0.04
    rounding.
    """
    ca = max(0.0, min(30.0, ca))
    cw_target = ca * (10.0 / 30.0)
    hw_target = ca * (10.0 / 30.0)
    fa_target = ca * (5.0 / 30.0)
    sa_target = ca * (5.0 / 30.0)
    cw = round(min(10.0, cw_target), 2)
    hw = round(min(10.0, hw_target), 2)
    fa = round(min(5.0, fa_target), 2)
    sa = round(min(5.0, sa_target), 2)
    return (cw, hw, fa, sa)


# ---------------------------------------------------------------------------
def _discover_subject_blocks(ws) -> List[Tuple[str, Tuple[int, int, int]]]:
    """Walk merged ranges in row 2 to find subject blocks.

    Returns a list of `(name, (ca_col, ex_col, tot_col))` for each subject.
    Anything starting at column X or later is ignored.
    """
    out: List[Tuple[str, Tuple[int, int, int]]] = []
    for rng in ws.merged_cells.ranges:
        if rng.min_row != 2 or rng.min_col < 3:
            continue
        if rng.max_col >= 24:  # X or beyond → administrative column
            continue
        if rng.max_col - rng.min_col + 1 != 3:
            # Not a 3-column subject block — skip.
            continue
        top_left = ws.cell(row=rng.min_row, column=rng.min_col)
        if isinstance(top_left, MergedCell):
            continue
        name = str(top_left.value or "").strip()
        if not name:
            continue
        out.append((name, (rng.min_col, rng.min_col + 1, rng.min_col + 2)))
    # Stable order: left-to-right by min_col.
    out.sort(key=lambda x: x[1][0])
    return out


def _read_score(ws, row: int, col: int, label: str, *, lo: float, hi: float) -> float:
    """Same rules as format_a parser — None is 0, text is an error."""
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
