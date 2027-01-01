"""Programmatic fixture builders for parser tests.

We build xlsx files in-test rather than committing binary fixtures. This
keeps the repo small and lets us vary inputs cheaply.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Mapping

from openpyxl import Workbook


def write_format_a(
    path: Path,
    *,
    school: str = "AUGMAT NURSERY AND PRIMARY SCHOOL, MAKURDI.",
    subject: str = "P H E",
    class_name: str = "Primary 5",
    term: str = "1",
    session: str = "2024/2025",
    students: Iterable[Mapping] = (),
) -> Path:
    """Create a Format A workbook mirroring the school sample."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["A1"] = school
    ws.merge_cells("A1:L1")
    ws["A2"] = "CONTINOUS ASSESSMENT SCORE SHEET."
    ws.merge_cells("A2:L2")
    ws["A3"] = f"SUBJECT:  {subject}  "
    ws["D3"] = f"CLASS: {class_name}"
    ws["G3"] = f"TERM: {term}"
    ws["J3"] = f"SESSION: {session}"
    ws.merge_cells("A3:C3")
    ws.merge_cells("D3:F3")
    ws.merge_cells("G3:I3")

    headers = [
        "S/NO", "NAME OF STUDENT",
        "CLASS WORK 5MARKS", "HOME WORK 5MARKS",
        "FIRST ASSESSMENT 10 MARKS", "SECOND ASSESSMENT 10 MARK",
        "CA / TOTAL 30 MARKS", "EXAM 70MARKS",
        "GRAND TOTAL 100 MARKS", "SUBJECT POSITION",
        "GRADE", "REMARK",
    ]
    for i, h in enumerate(headers, start=1):
        ws.cell(row=4, column=i, value=h)

    for idx, stu in enumerate(students, start=1):
        r = 4 + idx
        ws.cell(row=r, column=1, value=idx)
        ws.cell(row=r, column=2, value=stu.get("name", f"Student {idx}"))
        ws.cell(row=r, column=3, value=stu.get("cw", 0))
        ws.cell(row=r, column=4, value=stu.get("hw", 0))
        ws.cell(row=r, column=5, value=stu.get("a1", 0))
        ws.cell(row=r, column=6, value=stu.get("a2", 0))
        ws.cell(row=r, column=7, value=f"=C{r}+D{r}+E{r}+F{r}")
        ws.cell(row=r, column=8, value=stu.get("exam", 0))
        ws.cell(row=r, column=9, value=f"=G{r}+H{r}")
        ws.cell(row=r, column=10, value=f"=RANK(I{r},$I$5:$I$49)")
        ws.cell(row=r, column=11, value=f'=IF(I{r}>=75,"A",IF(I{r}>=65,"B",IF(I{r}>=55,"C",IF(I{r}>=40,"D","E"))))')
        ws.cell(row=r, column=12, value='="OK"')

    wb.save(path)
    return path


def write_format_b(
    path: Path,
    *,
    class_name: str = "Primary Five",
    subjects: Iterable[str] = ("MATHEMATICS", "ENGLISH", "BASIC SCIENCE AND TECH"),
    students: Iterable[Mapping] = (),
) -> Path:
    """Create a Format B workbook mirroring the school sample."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["B1"] = class_name

    subjects = list(subjects)
    col = 3  # column C is the first subject CA
    subject_ranges = []
    for subj in subjects:
        ca_col = col
        ex_col = col + 1
        tot_col = col + 2
        ws.cell(row=2, column=ca_col, value=subj)
        ws.merge_cells(start_row=2, start_column=ca_col, end_row=2, end_column=tot_col)
        ws.cell(row=3, column=ca_col, value="CA")
        ws.cell(row=3, column=ex_col, value="EX")
        ws.cell(row=3, column=tot_col, value="TOT")
        subject_ranges.append((subj, ca_col, ex_col, tot_col))
        col += 3

    # Admin columns
    grand_col = 3 + 3 * len(subjects)  # X-equivalent
    avg_col = grand_col + 1
    pos_col = grand_col + 2
    ws.cell(row=2, column=grand_col, value="GRAND  TOTAL")
    ws.cell(row=2, column=avg_col, value="AVERAGE SCORE")
    ws.cell(row=2, column=pos_col, value="CLASS POSITION")

    ws["A3"] = "S/NO"
    ws["B3"] = "NAMES OF STUDENTS "

    for idx, stu in enumerate(students, start=1):
        r = 3 + idx
        # Empty dict means "skip this row" (test simulates trailing padding).
        if not stu:
            continue
        ws.cell(row=r, column=1, value=idx)
        ws.cell(row=r, column=2, value=stu.get("name", f"Student {idx}"))
        scores = stu.get("scores", {}) or {}
        for subj, ca_col, ex_col, _tot_col in subject_ranges:
            ca = scores.get(subj, {}).get("ca", 0)
            ex = scores.get(subj, {}).get("ex", 0)
            ws.cell(row=r, column=ca_col, value=ca)
            ws.cell(row=r, column=ex_col, value=ex)

    wb.save(path)
    return path


def write_format_c(
    path: Path,
    *,
    sheets: Iterable[Mapping] = (),
) -> Path:
    """Create a Format C workbook mirroring the school year-end export.

    Each `sheet` mapping must provide:
        title             — sheet name (e.g. "PRE-SCHOOL")
        class_label       — value for row 1 col B (e.g. "PRE SCHOOL")
        subjects          — list of subject names, e.g.
                            ["NUMBER CONCEPT", "LANGUAGE ART", ...]
        students          — list of {"name": str, "scores": {subj: {1: x, 2: y, 3: z}}}

    Layout produced per sheet:
        row 1:                 class name in col B
        row 2:                 merged 6-col headers per subject (col C onwards)
        row 3:                 "S/NO", "NAMES OF STUDENTS", per-subject
                               "1st term" / "2nd term" / "3rd term" /
                               "Yearly total" / "AVG" / "Position" + 3 summary cols
        row 4+:                per-student rows
    """
    wb = Workbook()
    wb.remove(wb.active)  # drop the auto-created Sheet

    for sheet in sheets:
        ws = wb.create_sheet(sheet["title"])
        ws.cell(row=1, column=2, value=sheet["class_label"])
        subjects = list(sheet.get("subjects", []))

        col = 3
        subject_ranges = []
        for subj in subjects:
            ws.cell(row=2, column=col, value=subj)
            ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=col + 5)
            ws.cell(row=3, column=col + 0, value="1st term")
            ws.cell(row=3, column=col + 1, value="2nd term")
            ws.cell(row=3, column=col + 2, value="3rd term")
            ws.cell(row=3, column=col + 3, value="Yearly total")
            ws.cell(row=3, column=col + 4, value="AVG")
            ws.cell(row=3, column=col + 5, value="Position")
            subject_ranges.append((subj, col))
            col += 6

        # Three summary cols at the end (Sum, Average, Position).
        ws.cell(row=2, column=col + 0, value="Sum of yearly total")
        ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=col + 2)
        ws.cell(row=3, column=col + 0, value="Sum of yearly total")
        ws.cell(row=3, column=col + 1, value="Average of total")
        ws.cell(row=3, column=col + 2, value="Class position")

        ws.cell(row=3, column=1, value="S/NO")
        ws.cell(row=3, column=2, value="NAMES OF STUDENTS")

        for idx, stu in enumerate(sheet.get("students", []), start=1):
            r = 3 + idx
            ws.cell(row=r, column=1, value=idx)
            ws.cell(row=r, column=2, value=stu["name"])
            scores = stu.get("scores", {})
            for subj, base_col in subject_ranges:
                per_term = scores.get(subj, {})
                t1 = per_term.get(1, 0)
                t2 = per_term.get(2, 0)
                t3 = per_term.get(3, 0)
                ws.cell(row=r, column=base_col + 0, value=t1)
                ws.cell(row=r, column=base_col + 1, value=t2)
                ws.cell(row=r, column=base_col + 2, value=t3)
                # Yearly total / AVG / Position — formulas so excel
                # evaluates them, but the parser only reads raw cells.
                ws.cell(
                    row=r,
                    column=base_col + 3,
                    value=f"={_xlcol(base_col + 0)}{r}+{_xlcol(base_col + 1)}{r}+{_xlcol(base_col + 2)}{r}",
                )
                ws.cell(
                    row=r,
                    column=base_col + 4,
                    value=f"=({_xlcol(base_col + 0)}{r}+{_xlcol(base_col + 1)}{r}+{_xlcol(base_col + 2)}{r})/3",
                )

    wb.save(path)
    return path


def _xlcol(col: int) -> str:
    """Convert 1-indexed column to Excel letter (1 → 'A', 27 → 'AA')."""
    out = []
    while col > 0:
        col, rem = divmod(col - 1, 26)
        out.append(chr(65 + rem))
    return "".join(reversed(out))
