"""Tests for results.services.validation.range_check.

These tests pin the per-component bounds:
    classwork         ∈ [0, 10]
    homework          ∈ [0, 10]
    first_assessment  ∈ [0, 5]
    second_assessment ∈ [0, 5]
    exam_score        ∈ [0, 70]
    total             ≤ 100
"""
from __future__ import annotations

import pytest

from results.services.parsers.common import ParsedFile, ParsedRow, StudentScores
from results.services.validation.common import Severity
from results.services.validation.range_check import check_ranges


def _make_parsed(subjects_and_cells: dict, sheet: str = "Sheet1", source: str = "b") -> ParsedFile:
    """Build a tiny ParsedFile with one student row.

    `subjects_and_cells` is a dict of subject_name -> (cw, hw, fa, sa, exam).
    """
    student = StudentScores(
        student_name="Test Student",
        scores={name: tuple(cell) for name, cell in subjects_and_cells.items()},
    )
    return ParsedFile(
        rows=[ParsedRow(
            class_name="Primary Five",
            students=[student],
            term="1",
            academic_year="2024/2025",
            source=source,
            sheet=sheet,
            raw_filename="",
        )],
        raw_filename="",
    )


def test_all_components_in_range_no_issue():
    parsed = _make_parsed({"MATHEMATICS": (8.0, 7.0, 4.0, 3.0, 50.0)})
    assert check_ranges(parsed) == []


def test_format_b_split_in_range_no_issue():
    """A proportional split from Format B (cw=8, hw=10, fa=5, sa=4, exam=50)."""
    parsed = _make_parsed({"MATHEMATICS": (8.0, 10.0, 5.0, 4.0, 50.0)}, source="b")
    assert check_ranges(parsed) == []


def test_classwork_above_10_blocks():
    parsed = _make_parsed({"MATHEMATICS": (11.0, 5.0, 2.0, 3.0, 50.0)})
    issues = check_ranges(parsed)
    assert len(issues) == 1
    assert issues[0].severity == Severity.BLOCK
    assert "classwork" in issues[0].raw_value
    assert "10" in issues[0].detail


def test_homework_below_zero_blocks():
    parsed = _make_parsed({"MATHEMATICS": (5.0, -1.0, 2.0, 3.0, 50.0)})
    issues = check_ranges(parsed)
    assert any("homework" in i.raw_value for i in issues)


def test_first_assessment_above_5_blocks():
    parsed = _make_parsed({"MATHEMATICS": (5.0, 5.0, 6.0, 3.0, 50.0)})
    issues = check_ranges(parsed)
    assert any("first_assessment" in i.raw_value for i in issues)


def test_second_assessment_above_5_blocks():
    parsed = _make_parsed({"MATHEMATICS": (5.0, 5.0, 2.0, 6.0, 50.0)})
    issues = check_ranges(parsed)
    assert any("second_assessment" in i.raw_value for i in issues)


def test_exam_above_70_blocks():
    parsed = _make_parsed({"MATHEMATICS": (5.0, 5.0, 2.0, 3.0, 75.0)})
    issues = check_ranges(parsed)
    assert any("exam" in i.raw_value for i in issues)


def test_total_above_100_blocks():
    """Even when each component is in range, sum > 100 is a BLOCK."""
    parsed = _make_parsed({"MATHEMATICS": (10.0, 10.0, 5.0, 5.0, 75.0)})
    issues = check_ranges(parsed)
    total_issues = [i for i in issues if "total" in i.raw_value]
    assert total_issues, f"expected a total BLOCK, got {issues}"
    assert total_issues[0].severity == Severity.BLOCK


def test_max_values_no_issue():
    """The exact-cap values must NOT trigger a BLOCK."""
    parsed = _make_parsed({"MATHEMATICS": (10.0, 10.0, 5.0, 5.0, 70.0)})
    issues = check_ranges(parsed)
    assert issues == []


def test_multi_subject_multi_sheet_in_range_no_issue():
    """Sanity: multiple subjects across multiple sheets, all in range."""
    student1 = StudentScores(
        student_name="Aaa Bbb",
        scores={"MATHEMATICS": (8.0, 7.0, 4.0, 3.0, 50.0)},
    )
    student2 = StudentScores(
        student_name="Aaa Bbb",
        scores={"ENGLISH": (7.0, 6.0, 4.0, 3.0, 45.0)},
    )
    student3 = StudentScores(
        student_name="Aaa Bbb",
        scores={"BASIC SCIENCE": (9.0, 8.0, 5.0, 4.0, 60.0)},
    )
    parsed = ParsedFile(rows=[
        ParsedRow(class_name="P5", students=[student1], sheet="Sheet1",
                  source="b", term="1", academic_year="2024/2025", raw_filename=""),
        ParsedRow(class_name="P5", students=[student2], sheet="Sheet2",
                  source="b", term="1", academic_year="2024/2025", raw_filename=""),
        ParsedRow(class_name="P5", students=[student3], sheet="Sheet3",
                  source="b", term="1", academic_year="2024/2025", raw_filename=""),
    ], raw_filename="")
    issues = check_ranges(parsed)
    assert issues == []