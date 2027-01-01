"""Common types shared by every parser.

`ParsedFile` is the uniform downstream shape. A parser does **not** know
about SubjectScore rows; it produces a list of per-class student score
maps that the validation + import pipeline consume.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Tuple


# A single score cell: (classwork, homework, first_assessment, second_assessment, exam)
ScoreCell = Tuple[float, float, float, float, float]

# Map of subject name -> score cell.
SubjectScoreMap = Dict[str, ScoreCell]


class ParseError(Exception):
    """A cell-level parse error. Carries row, column (1-indexed) and a human message."""

    def __init__(self, *, row: int, column: int, message: str):
        self.row = row
        self.column = column
        self.message = message
        super().__init__(f"row={row}, col={column}: {message}")


@dataclass
class StudentScores:
    """One student row's worth of scores."""
    student_name: str
    scores: SubjectScoreMap = field(default_factory=dict)


@dataclass
class ParsedRow:
    """One class's extracted scores.

    class_name    — e.g. 'Primary 5' (may be empty for Format A when the
                    header cell is blank — the caller must fill this in)
    students      — list of StudentScores; one per row in the workbook
    term          — extracted if present, else None
    academic_year — extracted if present, else None
    source        — 'a' or 'b'
    sheet         — sheet name (Format B has multiple; Format A has one)
    raw_filename  — basename of the source file
    """
    class_name: str
    students: List[StudentScores] = field(default_factory=list)
    term: Optional[str] = None
    academic_year: Optional[str] = None
    source: str = "?"
    sheet: str = "Sheet1"
    raw_filename: str = ""


@dataclass
class ParsedFile:
    """A whole workbook's worth of parsed data.

    May contain multiple rows (one per sheet in Format B) or just one row
    (Format A). Format A's single row carries one subject; Format B's
    rows carry many subjects each.
    """
    rows: List[ParsedRow] = field(default_factory=list)
    raw_filename: str = ""
    errors: List[ParseError] = field(default_factory=list)
