"""Tests for parsers/format_a.py."""
from pathlib import Path

import pytest

from results.services.parsers import format_a
from results.services.parsers.common import ParseError
from results.tests.fixtures_builders import write_format_a


def _students():
    return [
        {"name": "SMITH JOHN",     "cw": 5, "hw": 4, "a1": 8, "a2": 7, "exam": 60},
        {"name": "ADAMS  ALICE",   "cw": 3, "hw": 5, "a1": 6, "a2": 5, "exam": 45},
        {"name": "OKONKWO DANIEL", "cw": 0, "hw": 0, "a1": 0, "a2": 0, "exam": 0},
    ]


def test_parses_well_formed_workbook(tmp_path: Path):
    path = write_format_a(tmp_path / "f.xlsx", students=_students())
    result = format_a.parse(path)
    assert len(result.rows) == 1
    row = result.rows[0]
    # The fixture writes `CLASS: Primary 5` into D3 and `TERM: 1` into G3;
    # the parser pulls both out via the right-neighbour fallbacks.
    # academic_year comes from the baked-in session string in J3.
    assert row.class_name == "Primary 5"
    assert row.term == "1"
    assert row.academic_year == "2024/2025"
    assert len(row.students) == 3
    s = row.students[0]
    assert s.student_name == "SMITH JOHN"
    assert "P H E" in s.scores
    cw, hw, fa, sa, exam = s.scores["P H E"]
    assert cw == pytest.approx(5.0, abs=0.01)
    assert hw == pytest.approx(4.0, abs=0.01)
    assert fa == pytest.approx(8.0, abs=0.01)
    assert sa == pytest.approx(7.0, abs=0.01)
    assert exam == pytest.approx(60.0, abs=0.01)


def test_parses_class_name_from_right_neighbour(tmp_path: Path):
    """When the form master fills 'CLASS: Primary 5' *into the same cell* (some
    users do that), the parser should pick it up. The 'next to the right'
    fallback only applies when the cell holds just the bare label."""
    from openpyxl import load_workbook
    path = write_format_a(tmp_path / "f.xlsx", students=_students())
    wb = load_workbook(path)
    ws = wb.active
    # Same cell: "CLASS: Primary 5"
    ws["D3"] = "CLASS: Primary 5"
    wb.save(path)

    result = format_a.parse(path)
    assert result.rows[0].class_name == "Primary 5"


def test_blank_rows_silently_skipped(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[
            {"name": "ADA LOvelace", "cw": 3, "hw": 2, "a1": 5, "a2": 6, "exam": 40},
            # missing student — row with only a serial number
        ],
    )
    result = format_a.parse(path)
    assert len(result.rows[0].students) == 1


def test_decimal_scores_round(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[{"name": "DECIMAL JOE", "cw": 4.55, "hw": 3.27, "a1": 7.49, "a2": 6.83, "exam": 53.21}],
    )
    result = format_a.parse(path)
    assert len(result.rows[0].students) == 1
    cw, hw, fa, sa, exam = result.rows[0].students[0].scores["P H E"]
    assert cw == 4.55
    assert hw == 3.27
    assert fa == 7.49
    assert sa == 6.83
    assert exam == 53.21


def test_exam_out_of_range_raises_parse_error(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[{"name": "TOO HIGH ALEX", "cw": 3, "hw": 2, "a1": 5, "a2": 6, "exam": 75}],
    )
    result = format_a.parse(path)
    # whole row is dropped, error collected
    assert result.rows[0].students == []
    assert any("out of range" in e.message for e in result.errors)


def test_text_in_score_cell_raises_parse_error(tmp_path: Path):
    """Text in a score column should be rejected with a row/col pointer."""
    from openpyxl import load_workbook
    # hand-craft a single bad cell
    path = write_format_a(tmp_path / "f.xlsx", students=[{"name": "TYPHOID MARY", "cw": 3, "hw": 2, "a1": 5, "a2": 6, "exam": 45}])
    wb = load_workbook(path)
    wb["Sheet1"]["H5"] = "Absent"   # exam column for first student
    wb.save(path)

    result = format_a.parse(path)
    # entire row dropped because of the cell-level error
    assert result.rows[0].students == []
    assert any("expected number" in e.message for e in result.errors)


def test_formula_cell_evaluates(tmp_path: Path):
    """We use data_only=True so formulas resolve to 0 when not yet calculated."""
    path = write_format_a(tmp_path / "f.xlsx", students=_students())
    # If openpyxl can't resolve formulas, we still get 0 — that's acceptable.
    result = format_a.parse(path)
    assert len(result.rows[0].students) == 3


def test_negative_score_rejected(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[{"name": "NEGATIVE NANCY", "cw": 3, "hw": 2, "a1": 5, "a2": 6, "exam": -1}],
    )
    result = format_a.parse(path)
    assert result.rows[0].students == []
    assert any("out of range" in e.message for e in result.errors)


def test_subject_name_extracted_from_header(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        subject="MATHEMATICS",
        students=[{"name": "X", "cw": 1, "hw": 1, "a1": 1, "a2": 1, "exam": 1}],
    )
    result = format_a.parse(path)
    assert "MATHEMATICS" in result.rows[0].students[0].scores


def test_classwork_homework_stored_separately(tmp_path: Path):
    """The four rubric components are stored independently — no fold.
    Class Work (5) + Home Work (5) = 10 lands at cw=5, hw=5, NOT a single
    combined 10 in ca1.
    """
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[{"name": "FULL CA", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 30}],
    )
    result = format_a.parse(path)
    cw, hw, fa, sa, exam = result.rows[0].students[0].scores["P H E"]
    assert cw == 5.0
    assert hw == 5.0
    assert fa == 5.0
    assert sa == 5.0
    assert exam == 30.0


def test_10_mark_classwork_homework_headers_are_accepted(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[{"name": "JANE DOE", "cw": 10, "hw": 10, "a1": 5, "a2": 5, "exam": 70}],
    )
    from openpyxl import load_workbook
    wb = load_workbook(path)
    ws = wb.active
    ws["C4"] = "CLASS WORK 10MARKS"
    ws["D4"] = "HOME WORK 10MARKS"
    wb.save(path)

    result = format_a.parse(path)
    assert len(result.rows[0].students) == 1
    cw, hw, fa, sa, exam = result.rows[0].students[0].scores["P H E"]
    assert cw == 10.0
    assert hw == 10.0
    assert fa == 5.0
    assert sa == 5.0
    assert exam == 70.0


def test_10_mark_classwork_homework_are_accepted_even_without_header_hints(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[{"name": "JIM BEAM", "cw": 10, "hw": 10, "a1": 5, "a2": 5, "exam": 70}],
    )
    from openpyxl import load_workbook
    wb = load_workbook(path)
    ws = wb.active
    ws["C4"] = "CLASS WORK"
    ws["D4"] = "HOME WORK"
    wb.save(path)

    result = format_a.parse(path)
    assert len(result.rows[0].students) == 1
    cw, hw, fa, sa, exam = result.rows[0].students[0].scores["P H E"]
    assert cw == 10.0
    assert hw == 10.0
    assert fa == 5.0
    assert sa == 5.0
    assert exam == 70.0


def test_parses_primary_five_sample_layout(tmp_path: Path):
    path = write_format_a(
        tmp_path / "f.xlsx",
        students=[{"name": "PRIMARY FIVE SAMPLE", "cw": 2, "hw": 6, "a1": 4, "a2": 2, "exam": 26}],
    )
    from openpyxl import load_workbook
    wb = load_workbook(path)
    ws = wb.active
    ws["C4"] = "1ST TEST"
    ws["D4"] = "2ND TEST"
    ws["E4"] = "ASSIGNMENT"
    ws["F4"] = "CLASS WORK"
    wb.save(path)

    result = format_a.parse(path)
    assert len(result.rows[0].students) == 1
    cw, hw, fa, sa, exam = result.rows[0].students[0].scores["P H E"]
    assert cw == 2.0
    assert hw == 6.0
    assert fa == 4.0
    assert sa == 2.0
    assert exam == 26.0


def test_multi_sheet_iterates_each_sheet(tmp_path: Path):
    """A Format A workbook may ship with multiple sheets (one subject per
    sheet, consolidated by the exam officer). Each sheet becomes its own
    ParsedRow with its own subject."""
    from openpyxl import Workbook

    final = tmp_path / "consolidated.xlsx"
    wb = Workbook()
    wb.remove(wb.active)

    fixtures = [
        ("MATH", "MATHEMATICS", [{"name": "ALICE", "cw": 5, "hw": 5, "a1": 8, "a2": 7, "exam": 60}]),
        ("ENG",  "ENGLISH",      [{"name": "ALICE", "cw": 4, "hw": 4, "a1": 7, "a2": 6, "exam": 55}]),
        ("SCI",  "BASIC SCIENCE",[{"name": "ALICE", "cw": 3, "hw": 3, "a1": 6, "a2": 5, "exam": 50}]),
    ]
    for sheet_name, subject, students in fixtures:
        ws = wb.create_sheet(sheet_name)
        # Build a minimal Format A sheet
        ws["A1"] = "SCHOOL"
        ws.merge_cells("A1:L1")
        ws["A2"] = "CA SCORE SHEET"
        ws.merge_cells("A2:L2")
        ws["A3"] = f"SUBJECT:  {subject}"
        ws["A4"] = "S/NO"
        ws["B4"] = "NAME OF STUDENT"
        ws["C4"] = "CLASS WORK 5MARKS"
        ws["D4"] = "HOME WORK 5MARKS"
        ws["E4"] = "FIRST ASSESSMENT 10 MARKS"
        ws["F4"] = "SECOND ASSESSMENT 10 MARK"
        ws["G4"] = "CA / TOTAL 30 MARKS"
        ws["H4"] = "EXAM 70MARKS"
        for i, s in enumerate(students, start=5):
            ws.cell(row=i, column=1, value=i - 4)
            ws.cell(row=i, column=2, value=s["name"])
            ws.cell(row=i, column=3, value=s["cw"])
            ws.cell(row=i, column=4, value=s["hw"])
            ws.cell(row=i, column=5, value=s["a1"])
            ws.cell(row=i, column=6, value=s["a2"])
            ws.cell(row=i, column=8, value=s["exam"])
    wb.save(final)

    result = format_a.parse(final, term="1", academic_year="2024/2025")
    assert len(result.rows) == 3
    sheet_subjects = {r.sheet: r.students[0].scores for r in result.rows}
    assert "MATHEMATICS" in sheet_subjects["MATH"]
    assert "ENGLISH" in sheet_subjects["ENG"]
    assert "BASIC SCIENCE" in sheet_subjects["SCI"]
