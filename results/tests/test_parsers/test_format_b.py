"""Tests for parsers/format_b.py."""
from pathlib import Path

import pytest

from results.services.parsers import format_b
from results.tests.fixtures_builders import write_format_b


def _students():
    return [
        {"name": "SMITH JOHN",   "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}},
        {"name": "ADA LOVELACE", "scores": {"MATHEMATICS": {"ca": 28, "ex": 65}, "ENGLISH": {"ca": 27, "ex": 70}}},
        {"name": "OKONKWO DAN",  "scores": {}},
    ]


def test_detects_multiple_subjects(tmp_path: Path):
    path = write_format_b(
        tmp_path / "f.xlsx",
        class_name="PRIMARY FIVE",
        subjects=("MATHEMATICS", "ENGLISH", "BASIC SCIENCE"),
        students=_students(),
    )
    result = format_b.parse(path)
    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.class_name == "PRIMARY FIVE"
    assert len(row.students) == 3
    smith = row.students[0]
    assert "MATHEMATICS" in smith.scores
    cw, hw, fa, sa, exam = smith.scores["MATHEMATICS"]
    # CA=25 was split: 25/30 ≈ 0.833 → cw=8.33, hw=0, fa=0, sa=0
    # (proportional split keeps the sum within ±0.04)
    assert round(cw + hw + fa + sa, 2) == pytest.approx(25.0, abs=0.04)
    assert exam == 60.0


def test_format_b_ca_split_preserves_total(tmp_path: Path):
    """The proportional split of CA=30 must produce cw=10, hw=10, fa=5, sa=5."""
    path = write_format_b(
        tmp_path / "f.xlsx",
        class_name="PRIMARY FIVE",
        subjects=("MATHEMATICS",),
        students=[{"name": "FULL", "scores": {"MATHEMATICS": {"ca": 30, "ex": 70}}}],
    )
    result = format_b.parse(path)
    cw, hw, fa, sa, exam = result.rows[0].students[0].scores["MATHEMATICS"]
    assert (cw, hw, fa, sa) == (10.0, 10.0, 5.0, 5.0)
    assert exam == 70.0


def test_format_b_ca_split_half_preserves_total(tmp_path: Path):
    """CA=15 → roughly half of each component. Sum must equal 15 ±0.04."""
    path = write_format_b(
        tmp_path / "f.xlsx",
        students=[{"name": "HALF", "scores": {"MATHEMATICS": {"ca": 15, "ex": 35}}}],
    )
    result = format_b.parse(path)
    cw, hw, fa, sa, _ = result.rows[0].students[0].scores["MATHEMATICS"]
    assert round(cw + hw + fa + sa, 2) == pytest.approx(15.0, abs=0.04)


def test_blank_rows_skipped(tmp_path: Path):
    path = write_format_b(
        tmp_path / "f.xlsx",
        students=_students() + [{}],   # trailing empty
    )
    result = format_b.parse(path)
    assert len(result.rows[0].students) == 3


def test_ca_out_of_range_caught(tmp_path: Path):
    path = write_format_b(
        tmp_path / "f.xlsx",
        students=[{"name": "TOO HIGH", "scores": {"MATHEMATICS": {"ca": 40, "ex": 50}}}],
    )
    result = format_b.parse(path)
    # Student kept (other scores aren't touched) but CA not added; error recorded.
    assert "MATHEMATICS" not in result.rows[0].students[0].scores
    assert any("out of range" in e.message for e in result.errors)


def test_text_in_score_caught(tmp_path: Path):
    from openpyxl import load_workbook
    path = write_format_b(
        tmp_path / "f.xlsx",
        students=[{"name": "TEXTER", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}}],
    )
    wb = load_workbook(path)
    wb["Sheet1"]["D4"] = "Absent"  # EX column for first student
    wb.save(path)

    result = format_b.parse(path)
    assert "MATHEMATICS" not in result.rows[0].students[0].scores
    assert any("expected number" in e.message for e in result.errors)


def test_class_name_extracted_from_b1(tmp_path: Path):
    path = write_format_b(tmp_path / "f.xlsx", class_name="Basic 4 Blue")
    result = format_b.parse(path)
    assert result.rows[0].class_name == "Basic 4 Blue"


def test_ex_out_of_range(tmp_path: Path):
    path = write_format_b(
        tmp_path / "f.xlsx",
        students=[{"name": "EXPLOSIVE", "scores": {"MATHEMATICS": {"ca": 20, "ex": 90}}}],
    )
    result = format_b.parse(path)
    assert "MATHEMATICS" not in result.rows[0].students[0].scores
    assert any("out of range" in e.message for e in result.errors)


def test_sheet_name_preserved(tmp_path: Path):
    from openpyxl import load_workbook
    path = write_format_b(tmp_path / "f.xlsx")
    wb = load_workbook(path)
    wb[wb.sheetnames[0]].title = "PRIMARY 5"
    wb.save(path)
    result = format_b.parse(path)
    assert result.rows[0].sheet == "PRIMARY 5"
