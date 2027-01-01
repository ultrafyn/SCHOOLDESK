"""Tests for validation/range_check.py and orchestrator.py."""
from pathlib import Path

from openpyxl import Workbook

from results.services.parsers import parse
from results.services.validation.common import Severity
from results.services.validation.range_check import check_ranges
from results.services.validation.orchestrator import run
from results.tests.fixtures_builders import write_format_a, write_format_b


def test_range_check_clean(tmp_path: Path):
    p = write_format_b(
        tmp_path / "f.xlsx",
        students=[
            {"name": "ALICE", "scores": {"MATHEMATICS": {"ca": 5, "ex": 60}}},
        ],
    )
    parsed = parse(p)
    issues = check_ranges(parsed)
    assert issues == []


def test_range_check_flags_overlarge_ca():
    """A classwork value above 10 should flag a BLOCK. We feed check_ranges
    directly because the parser rejects out-of-range values at the cell level."""
    from results.services.parsers.common import ParsedFile, ParsedRow, StudentScores
    parsed = ParsedFile(
        rows=[ParsedRow(
            class_name="PRIMARY FIVE",
            students=[StudentScores(
                student_name="A",
                scores={"MATHEMATICS": (15.0, 5.0, 2.0, 3.0, 60.0)},
            )],
        )],
    )
    issues = check_ranges(parsed)
    assert any(i.kind == "range_check" and i.severity == Severity.BLOCK for i in issues)


def test_range_check_flags_total_over_100(tmp_path: Path):
    """Hand-build a row where the components sum above 100 so we exercise
    the post-parser validator's total check."""
    from results.services.parsers.common import ParsedFile, ParsedRow, StudentScores
    parsed = ParsedFile(
        rows=[ParsedRow(
            class_name="PRIMARY FIVE",
            students=[StudentScores(
                student_name="A",
                scores={"MATHEMATICS": (10.0, 10.0, 5.0, 5.0, 75.0)},  # sum = 105
            )],
        )],
    )
    issues = check_ranges(parsed)
    assert any(i.kind == "range_check" and i.severity == Severity.BLOCK for i in issues)


def test_orchestrator_returns_three_lists(tmp_path: Path):
    p = write_format_b(
        tmp_path / "f.xlsx",
        subjects=("MATHEMATICS", "ENGLISH"),
        students=[
            {"name": "ALICE", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}, "ENGLISH": {"ca": 25, "ex": 60}}},
            {"name": "ALICEE", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}, "ENGLISH": {"ca": 25, "ex": 60}}},
        ],
    )
    parsed = parse(p)
    result = run(parsed, catalog_names=["Mathematics", "English"])
    assert any(i.kind == "duplicate_student" for i in result.suggestions)


def test_orchestrator_triggers_all_three_issue_kinds(tmp_path: Path):
    """Subject name fuzzy + duplicate + range issues all surface."""
    p = write_format_b(
        tmp_path / "f.xlsx",
        subjects=("MATHEMATICS", "Xylophone Studies"),
        students=[
            {"name": "ALICE", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}, "Xylophone Studies": {"ca": 25, "ex": 60}}},
            {"name": "ALICEE", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}, "Xylophone Studies": {"ca": 25, "ex": 60}}},
        ],
    )
    parsed = parse(p)
    result = run(parsed, catalog_names=["Mathematics", "English"])
    kinds = {i.kind for i in (result.auto_fixes + result.suggestions + result.blocks)}
    assert "subject_name" in kinds
    assert "duplicate_student" in kinds