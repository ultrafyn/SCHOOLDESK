"""Validation orchestrator.

Runs subject_match + duplicate_check + range_check on a ParsedFile and
returns a single ValidationResult. Pure data — no ORM, no Django.
"""
from __future__ import annotations

from typing import Iterable, List

from results.services.parsers.common import ParsedFile
from results.services.validation.common import (
    Issue,
    Severity,
    ValidationResult,
)
from results.services.validation.duplicate_check import find_duplicates
from results.services.validation.range_check import check_ranges
from results.services.validation.subject_match import match_subjects


def run(parsed: ParsedFile, catalog_names: Iterable[str]) -> ValidationResult:
    """Return a ValidationResult with three lists: auto_fixes, suggestions, blocks."""
    catalog = sorted(set(catalog_names))

    # Gather every distinct subject name appearing in the workbook.
    distinct_subjects: List[str] = []
    seen = set()
    for row in parsed.rows:
        for stu in row.students:
            for subj in stu.scores.keys():
                if subj and subj not in seen:
                    seen.add(subj)
                    distinct_subjects.append(subj)

    subject_issues = match_subjects(distinct_subjects, catalog)
    dup_issues = find_duplicates(parsed)
    range_issues = check_ranges(parsed)

    result = ValidationResult()
    for issue in subject_issues + dup_issues + range_issues:
        if issue.severity == Severity.AUTO:
            result.auto_fixes.append(issue)
        elif issue.severity == Severity.SUGGEST:
            result.suggestions.append(issue)
        else:
            result.blocks.append(issue)
    return result


def build_subject_map(parsed: ParsedFile, result: ValidationResult, decisions: dict) -> dict:
    """Apply user decisions and AUTO fixes to produce a canonical name map.

    `decisions` maps raw subject name -> chosen canonical name
    (or "NEW" if the user wants to create a new Subject on import).

    AUTO fixes are applied automatically unless overridden.
    """
    out = {}
    for issue in result.auto_fixes + result.suggestions:
        raw = issue.raw_value
        if raw in decisions:
            chosen = decisions[raw]
        else:
            chosen = issue.suggested_value  # for AUTO this is correct; for SUGGEST this is the default if user didn't act
        if chosen:
            out[raw] = chosen
    return out
