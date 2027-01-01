"""Range check — re-validates scores after the parser has produced them.

In practice, the parser catches out-of-range values. This module exists as
a belt-and-braces check after subject names have been resolved, so that
if any future parser is looser, the validator still enforces bounds.

Ranges mirror the model (`results.models.SubjectScore.clean`):
    classwork         ∈ [0, 10]
    homework          ∈ [0, 10]
    first_assessment  ∈ [0, 5]
    second_assessment ∈ [0, 5]
    exam_score        ∈ [0, 70]
    total (sum)       ≤ 100

It surfaces any individual component out of range and totals > 100 as
BLOCKs rather than warnings, since they indicate corrupted data.
"""
from __future__ import annotations

from typing import List

from results.services.parsers.common import ParsedFile
from results.services.validation.common import Issue, Severity


CW_MAX = 10.0
HW_MAX = 10.0
FA_MAX = 5.0
SA_MAX = 5.0
EXAM_MAX = 70.0
TOTAL_MAX = 100.0


def check_ranges(parsed: ParsedFile) -> List[Issue]:
    issues: List[Issue] = []
    for row in parsed.rows:
        for idx, stu in enumerate(row.students):
            for subj_name, (cw, hw, fa, sa, exam) in stu.scores.items():
                if not (0 <= cw <= CW_MAX):
                    issues.append(_range_issue(row.sheet, idx, subj_name, "classwork", cw, lo=0, hi=CW_MAX))
                if not (0 <= hw <= HW_MAX):
                    issues.append(_range_issue(row.sheet, idx, subj_name, "homework", hw, lo=0, hi=HW_MAX))
                if not (0 <= fa <= FA_MAX):
                    issues.append(_range_issue(row.sheet, idx, subj_name, "first_assessment", fa, lo=0, hi=FA_MAX))
                if not (0 <= sa <= SA_MAX):
                    issues.append(_range_issue(row.sheet, idx, subj_name, "second_assessment", sa, lo=0, hi=SA_MAX))
                if not (0 <= exam <= EXAM_MAX):
                    issues.append(_range_issue(row.sheet, idx, subj_name, "exam", exam, lo=0, hi=EXAM_MAX))
                total = cw + hw + fa + sa + exam
                if total > TOTAL_MAX + 0.01:
                    issues.append(Issue(
                        kind="range_check",
                        severity=Severity.BLOCK,
                        raw_value=f"{subj_name} total={total}",
                        sheet=row.sheet,
                        row_index=idx,
                        detail=f"Total {total} exceeds {TOTAL_MAX}",
                    ))
    return issues


def _range_issue(sheet, row_index, subj, field, value, *, lo, hi) -> Issue:
    return Issue(
        kind="range_check",
        severity=Severity.BLOCK,
        raw_value=f"{subj} {field}={value}",
        sheet=sheet,
        row_index=row_index,
        detail=f"{field} value {value} out of [{lo}, {hi}]",
    )