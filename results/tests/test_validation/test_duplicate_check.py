"""Tests for validation/duplicate_check.py."""
from pathlib import Path

from openpyxl import Workbook

from results.services.parsers import parse
from results.services.validation.common import Severity
from results.services.validation.duplicate_check import find_duplicates


def _write_workbook(path: Path, *, class_name: str = "Primary 5", students=None):
    """Build a minimal Format B workbook so parse() can read it."""
    wb = Workbook()
    ws = wb.active
    ws["B1"] = class_name
    ws.cell(row=2, column=3, value="MATHEMATICS")
    ws.merge_cells(start_row=2, start_column=3, end_row=2, end_column=5)
    ws.cell(row=3, column=3, value="CA")
    ws.cell(row=3, column=4, value="EX")
    ws.cell(row=3, column=5, value="TOT")
    ws["A3"] = "S/NO"
    ws["B3"] = "NAMES OF STUDENTS "
    for i, stu in enumerate(students or []):
        r = 3 + i + 1   # data starts at row 4
        ws.cell(row=r, column=1, value=i + 1)
        ws.cell(row=r, column=2, value=stu)
    wb.save(path)


def test_exact_duplicates_flagged(tmp_path: Path):
    p = tmp_path / "f.xlsx"
    _write_workbook(p, students=["SMITH JOHN", "smith john", "DOE JANE"])
    parsed = parse(p)
    issues = find_duplicates(parsed)
    assert len(issues) >= 1
    assert any("smith" in (i.raw_value + i.suggested_value).lower() for i in issues)


def test_fuzzy_duplicates_flagged(tmp_path: Path):
    p = tmp_path / "f.xlsx"
    _write_workbook(p, students=["OKAFOR MICHAEL", "OKAFOR MICHALE"])
    parsed = parse(p)
    issues = find_duplicates(parsed)
    assert any(i.severity == Severity.SUGGEST for i in issues)


def test_no_duplicates_clean(tmp_path: Path):
    from results.tests.fixtures_builders import write_format_b
    p = write_format_b(
        tmp_path / "f.xlsx",
        students=[
            {"name": "ADA LOVELACE", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}},
            {"name": "GRACE HOPPER", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}},
        ],
    )
    parsed = parse(p)
    issues = find_duplicates(parsed)
    assert issues == []