"""Duplicate student detection within the same class.

Per spec DC-9: SequenceMatcher ratio on last_name + first_name ≥ 0.85
flags as a possible duplicate. The user decides whether to merge.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List, Tuple

from results.services.parsers.common import ParsedFile, ParsedRow
from results.services.validation.common import Issue, Severity


DUPLICATE_THRESHOLD = 0.85


def find_duplicates(parsed: ParsedFile) -> List[Issue]:
    """For each ParsedRow, pairwise-check student names for similarity.

    Issues raised are always SUGGEST — the user has to merge manually.
    """
    issues: List[Issue] = []
    for row in parsed.rows:
        issues.extend(_duplicates_in_row(row))
    return issues


def _duplicates_in_row(row: ParsedRow) -> List[Issue]:
    students = row.students
    issues: List[Issue] = []
    seen: Dict[str, int] = {}     # normalised name -> first row_index

    for idx, stu in enumerate(students):
        norm = _normalise_name(stu.student_name)
        if not norm:
            continue
        if norm in seen:
            prev_idx = seen[norm]
            issues.append(Issue(
                kind="duplicate_student",
                severity=Severity.SUGGEST,
                raw_value=stu.student_name,
                suggested_value=students[prev_idx].student_name,
                confidence=1.0,
                sheet=row.sheet,
                row_index=idx,
                detail=f"Exact duplicate of row {prev_idx + 1}",
            ))
            continue
        # fuzzy against all earlier students in the same class
        duplicate_found = False
        for prev_norm, prev_idx in list(seen.items()):
            score = SequenceMatcher(None, norm, prev_norm).ratio()
            if score >= DUPLICATE_THRESHOLD and score < 1.0:
                issues.append(Issue(
                    kind="duplicate_student",
                    severity=Severity.SUGGEST,
                    raw_value=stu.student_name,
                    suggested_value=students[prev_idx].student_name,
                    confidence=round(score, 4),
                    sheet=row.sheet,
                    row_index=idx,
                    detail=f"Fuzzy duplicate of row {prev_idx + 1}",
                ))
                duplicate_found = True
                break
        if not duplicate_found:
            seen[norm] = idx

    return issues


def _normalise_name(name: str) -> str:
    return " ".join(name.lower().split()) if name else ""
