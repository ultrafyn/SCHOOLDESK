"""Tests for parsers/format_c.py."""
from pathlib import Path

import pytest

from results.services.parsers import format_c
from results.services.parsers.common import ParseError
from results.tests.fixtures_builders import write_format_c


NURSERY_SUBJECTS = [
    "NUMBER CONCEPT", "LANGUAGE ART", "PRE-SCIENCE",
    "HANDWRITTING", "RHYMES", "C . R . S",
    "SOCIAL SKILLS", "P . H . E", "CREATIVE ART",
]


def _students():
    return [
        {"name": "ABUA TARTOR",
         "scores": {s: {1: 75, 2: 84, 3: 99} for s in NURSERY_SUBJECTS}},
        {"name": "ABUCHI VIVIAN",
         "scores": {s: {1: 0, 2: 30, 3: 54} for s in NURSERY_SUBJECTS}},
    ]


def test_parses_one_sheet(tmp_path: Path):
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "PRE-SCHOOL",
            "class_label": "PRE SCHOOL",
            "subjects": NURSERY_SUBJECTS,
            "students": _students(),
        }],
    )
    parsed = format_c.parse(path, term="1", academic_year="2024/2025")
    assert parsed.errors == []
    assert len(parsed.rows) == 1
    row = parsed.rows[0]
    assert row.class_name == "KINDERGARTEN"  # PRE SCHOOL → canonical
    assert row.sheet == "PRE-SCHOOL"
    assert row.term == "1"
    assert row.academic_year == "2024/2025"
    assert row.source == "c"
    assert len(row.students) == 2

    s = row.students[0]
    assert s.student_name == "ABUA TARTOR"
    # C . R . S and P . H . E collapse to canonical in _extract_subjects.
    assert "C.R.S" in s.scores
    assert "P.H.E" in s.scores
    cw, hw, fa, sa, exam = s.scores["NUMBER CONCEPT"]
    assert (cw, hw, fa, sa, exam) == (0.0, 0.0, 0.0, 0.0, 75.0)


def test_term_2_picks_second_column_of_each_block(tmp_path: Path):
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "PRE-SCHOOL",
            "class_label": "PRE SCHOOL",
            "subjects": NURSERY_SUBJECTS,
            "students": _students(),
        }],
    )
    parsed = format_c.parse(path, term="2", academic_year="2024/2025")
    _, _, _, _, exam = parsed.rows[0].students[0].scores["NUMBER CONCEPT"]
    assert exam == 84.0


def test_term_3_picks_third_column_of_each_block(tmp_path: Path):
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "PRE-SCHOOL",
            "class_label": "PRE SCHOOL",
            "subjects": NURSERY_SUBJECTS,
            "students": _students(),
        }],
    )
    parsed = format_c.parse(path, term="3", academic_year="2024/2025")
    _, _, _, _, exam = parsed.rows[0].students[0].scores["NUMBER CONCEPT"]
    assert exam == 99.0


def test_empty_template_sheet_skipped(tmp_path: Path):
    """A workbook with one populated sheet + one blank template emits
    one ParsedRow, no errors."""
    wb_input = [
        {"title": "PRE-SCHOOL",
         "class_label": "PRE SCHOOL",
         "subjects": NURSERY_SUBJECTS,
         "students": _students()},
        # Empty template — no students at all, only the header rows.
        {"title": "PRIMARY 1",
         "class_label": "Primary One",
         "subjects": ["MATHEMATICS", "ENGLISH"],
         "students": []},
    ]
    path = write_format_c(tmp_path / "f.xlsx", sheets=wb_input)
    parsed = format_c.parse(path, term="1", academic_year="2024/2025")
    assert len(parsed.rows) == 1
    assert parsed.errors == []


def test_all_three_terms_round_trip_through_parse(tmp_path: Path):
    """The same workbook parsed three times produces three different
    exam totals for the same student/subject — confirming the parser
    routes the right column per term."""
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "NURSERY 1",
            "class_label": "NURSERY ONE",
            "subjects": ["NUMBER CONCEPT"],
            "students": [{"name": "ALICE", "scores": {"NUMBER CONCEPT": {1: 10, 2: 20, 3: 30}}}],
        }],
    )
    cells = []
    for t in (1, 2, 3):
        parsed = format_c.parse(path, term=str(t), academic_year="2024/2025")
        cells.append(parsed.rows[0].students[0].scores["NUMBER CONCEPT"][4])
    assert cells == [10.0, 20.0, 30.0]


def test_unknown_class_label_reported_as_error(tmp_path: Path):
    """A sheet with an unknown class label doesn't crash the parse — it's
    recorded in ``parsed.errors`` so the review page can surface it and
    other sheets still come through."""
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "WEIRD",
            "class_label": "TWELFTH GRADE",  # not in our translation map
            "subjects": ["ENGLISH"],
            "students": [{"name": "Z", "scores": {"ENGLISH": {1: 50, 2: 50, 3: 50}}}],
        }],
    )
    parsed = format_c.parse(path, term="1", academic_year="2024/2025")
    assert parsed.rows == []
    assert len(parsed.errors) == 1
    assert "Unknown class label" in str(parsed.errors[0])


def test_class_label_translations(tmp_path: Path):
    """All known workbook labels map to the right canonical name."""
    cases = [
        ("PRE SCHOOL", "KINDERGARTEN"),
        ("NURSERY ONE", "NURSERY ONE"),
        ("NURSERY 1", "NURSERY ONE"),
        ("NURSERY TWO", "NURSERY TWO"),
        ("NURSERY THREE", "NURSERY THREE"),
        ("Primary One", "LOWER BASIC ONE"),
        ("Primary Five", "MIDDLE BASIC FIVE"),
        ("Primary Six", "MIDDLE BASIC SIX"),
    ]
    sheets = [
        {
            "title": f"sheet-{i}",
            "class_label": label,
            "subjects": ["MATH"],
            "students": [{"name": "X", "scores": {"MATH": {1: 1, 2: 1, 3: 1}}}],
        }
        for i, (label, _) in enumerate(cases)
    ]
    path = write_format_c(tmp_path / "f.xlsx", sheets=sheets)
    parsed = format_c.parse(path, term="1", academic_year="2024/2025")
    seen = sorted(r.class_name for r in parsed.rows)
    expected = sorted(expected_class for _, expected_class in cases)
    assert seen == expected


def test_term_required(tmp_path: Path):
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "PRE-SCHOOL",
            "class_label": "PRE SCHOOL",
            "subjects": NURSERY_SUBJECTS,
            "students": _students(),
        }],
    )
    with pytest.raises(ParseError) as exc_info:
        format_c.parse(path, term=None, academic_year="2024/2025")
    assert "term" in str(exc_info.value)


def test_academic_year_required(tmp_path: Path):
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "PRE-SCHOOL",
            "class_label": "PRE SCHOOL",
            "subjects": NURSERY_SUBJECTS,
            "students": _students(),
        }],
    )
    with pytest.raises(ParseError) as exc_info:
        format_c.parse(path, term="1", academic_year="")
    assert "academic_year" in str(exc_info.value)


def test_invalid_term_rejected(tmp_path: Path):
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "PRE-SCHOOL",
            "class_label": "PRE SCHOOL",
            "subjects": NURSERY_SUBJECTS,
            "students": _students(),
        }],
    )
    with pytest.raises(ParseError) as exc_info:
        format_c.parse(path, term="4", academic_year="2024/2025")
    assert "1, 2, or 3" in str(exc_info.value)


def test_blank_rows_silently_skipped(tmp_path: Path):
    """A row with no name in col B is silently dropped (form master
    pre-numbered slots below the actual student list)."""
    path = write_format_c(
        tmp_path / "f.xlsx",
        sheets=[{
            "title": "PRE-SCHOOL",
            "class_label": "PRE SCHOOL",
            "subjects": NURSERY_SUBJECTS,
            "students": _students(),
        }],
    )
    parsed = format_c.parse(path, term="1", academic_year="2024/2025")
    # Only two real students — no synthetic padding rows leaked.
    assert len(parsed.rows[0].students) == 2
