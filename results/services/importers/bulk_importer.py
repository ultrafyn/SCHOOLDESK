"""Bulk import of a parsed + approved file into the DB.

The whole import is wrapped in `transaction.atomic()`. On any exception
during the inner work, the transaction is rolled back; the DB row count
is unchanged.

Idempotent re-imports are supported via `update_or_create` keyed on
(student, subject, term, academic_year).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Dict, List, Optional

from contextlib import nullcontext
from django.db import transaction
from django.utils import timezone

from results.models import (
    ImportJob,
    Student,
    Subject,
    SubjectScore,
    SubjectOrder,
    ValidationIssue,
)
from results.services.parsers.common import ParsedFile, ParsedRow
from results.services.validation.common import (
    Issue,
    Severity,
    ValidationResult,
)


log = logging.getLogger(__name__)


@dataclass
class Decision:
    """One user decision on a single issue.

    `accepted` = True  → apply suggested_value (or user-typed `chosen_value`)
    `accepted` = False → drop the row / skip the rename
    `chosen_value` overrides `suggested_value` when set.
    """
    raw_value: str
    accepted: bool
    chosen_value: str = ""


@dataclass
class ImportResult:
    job: Optional[ImportJob] = None
    students_created: int = 0
    students_updated: int = 0
    scores_created: int = 0
    scores_updated: int = 0
    subjects_created: int = 0
    issues_persisted: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.error == "" and self.job is not None


def bulk_import(
    parsed: ParsedFile,
    validation: ValidationResult,
    decisions: Dict[str, Decision],
    *,
    term: str,
    academic_year: str,
    imported_by: str = "",
    source_filename: str = "",
    class_name: str = "",
    atomic: bool = True,
) -> ImportResult:
    """Write a parsed file's data into the DB.

    Parameters
    ----------
    parsed       : ParsedFile from `parsers.parse()`.
    validation   : ValidationResult from `validation.orchestrator.run()`.
    decisions    : Map of `raw_value -> Decision`. Decisions apply to
                   subject names (raw subject name -> canonical subject name
                   or "NEW" or "" to drop).
    term, academic_year : Authoritative values (the upload form supplied them).
    imported_by, source_filename : Audit fields.
    class_name   : Optional. When supplied, overrides the workbook-derived
                   class_name on every parsed row. The value must be one
                   of `SCHOOL_CLASSES` — the upload view validates this
                   before reaching here.
    atomic       : Whether to wrap the import in a transaction. When False,
                   callers may manage a larger transaction across multiple
                   imports.
    """
    result = ImportResult()

    # 1. Resolve subject name map from user decisions + auto-fixes
    subject_map = _resolve_subject_map(validation, decisions)

    try:
        if atomic:
            atomic_context = transaction.atomic()
        else:
            atomic_context = nullcontext()

        with atomic_context:
            job = ImportJob.objects.create(
                source_filename=source_filename or parsed.raw_filename,
                imported_at=timezone.now(),
                imported_by=imported_by,
                status="success",
            )

            student_counts = {"created": 0, "updated": 0}
            score_counts = {"created": 0, "updated": 0}
            subjects_created = 0

            for row in parsed.rows:
                # Override workbook-derived class_name if the upload form supplied one.
                if class_name:
                    row.class_name = class_name

                # Resolve authoritative term/year for this row.
                row_term = term or row.term
                row_year = academic_year or row.academic_year
                if not row_term or not row_year:
                    raise ValueError(
                        f"Missing term or academic_year for row in sheet '{row.sheet}'. "
                        "Both must be supplied."
                    )

                # 1a. Upsert students
                student_pk_by_name = _upsert_students(
                    row, student_counts, job
                )

                # 1b. Resolve subjects for this row
                row_subjects: Dict[str, Subject] = {}
                for raw_name in set(_subject_names_in_row(row)):
                    canonical = subject_map.get(raw_name, raw_name)
                    if not canonical or canonical.upper() == "SKIP":
                        continue
                    subj, created = Subject.objects.get_or_create(
                        name=canonical,
                        defaults={"section": "core"},
                    )
                    row_subjects[raw_name] = subj
                    if created:
                        subjects_created += 1
                        # Default SubjectOrder
                        SubjectOrder.objects.get_or_create(
                            subject=subj,
                            defaults={"display_order": 100, "is_active": True},
                        )

                # 1c. Upsert scores
                _upsert_scores(
                    row, student_pk_by_name, row_subjects,
                    row_term, row_year, score_counts, job,
                )

            # 2. Persist validation issues for the audit log
            issues_count = _persist_issues(job, validation, decisions)

            # 3. Update job counts
            job.student_count = student_counts["created"] + student_counts["updated"]
            job.score_count = score_counts["created"] + score_counts["updated"]
            job.error_count = len(validation.blocks)
            job.validation_issues_json = validation.to_dict()
            job.save()

            result.job = job
            result.students_created = student_counts["created"]
            result.students_updated = student_counts["updated"]
            result.scores_created = score_counts["created"]
            result.scores_updated = score_counts["updated"]
            result.subjects_created = subjects_created
            result.issues_persisted = issues_count

    except Exception as exc:
        log.exception("bulk_import failed")
        # We tried to insert a partial job above; either it never persisted
        # (transaction.atomic rolled back) or it did and the rollback wiped
        # it. Either way, we surface the error.
        result.error = f"{type(exc).__name__}: {exc}"
        result.job = None

    return result


# ---------------------------------------------------------------------------
def _resolve_subject_map(validation: ValidationResult, decisions: Dict[str, Decision]) -> Dict[str, str]:
    """Build `raw -> canonical` from auto_fixes + decisions."""
    out: Dict[str, str] = {}
    for issue in validation.auto_fixes:
        out[issue.raw_value] = issue.suggested_value
    for raw, dec in decisions.items():
        if dec.accepted:
            out[raw] = dec.chosen_value or out.get(raw, raw)
        else:
            # explicitly rejected — drop the subject by mapping to SKIP
            out[raw] = "SKIP"
    return out


def _subject_names_in_row(row: ParsedRow) -> List[str]:
    names: List[str] = []
    for stu in row.students:
        names.extend(stu.scores.keys())
    return names


def _upsert_students(row: ParsedRow, counts: dict, job: ImportJob) -> Dict[str, int]:
    """Upsert every student in the row, return map of name -> pk.

    We match new rows against existing students in the same class first,
    to avoid creating duplicate person records for minor spelling differences.
    """
    pks: Dict[str, int] = {}
    for stu in row.students:
        first, last, middle = _split_name(stu.student_name)
        defaults = {
            "first_name": first,
            "last_name": last,
            "middle_name": middle,
            "class_name": row.class_name,
        }
        if not first and not last:
            # No usable name; skip
            continue

        candidate = _find_existing_student(row.class_name, first, last, stu.student_name)
        if candidate is not None:
            obj = candidate
            created = False
        else:
            adm_no = f"{last or 'UNK'}-{first or 'UNK'}-{row.class_name}".upper().replace(" ", "_")
            obj, created = Student.objects.update_or_create(
                admission_no=adm_no,
                defaults=defaults,
            )
            if created:
                obj.created_by_import_job = job
                obj.save(update_fields=["created_by_import_job"])

        key = stu.student_name.strip()
        pks[key] = obj.pk
        if created:
            counts["created"] += 1
        else:
            counts["updated"] += 1
    return pks


def _find_existing_student(class_name: str, first: str, last: str, raw_name: str) -> Optional[Student]:
    """Find an existing student in the same class by exact or fuzzy name match."""
    base = Student.objects.filter(class_name=class_name)
    exact = base.filter(first_name=first, last_name=last).first()
    if exact:
        return exact

    if not first or not last:
        return None

    best_match: Optional[Student] = None
    best_score = 0.0
    for candidate in base.filter(last_name=last):
        score = SequenceMatcher(
            None,
            _normalise_name(first),
            _normalise_name(candidate.first_name),
        ).ratio()
        if score > best_score:
            best_score = score
            best_match = candidate

    if best_score >= 0.75:
        return best_match
    return None


def _split_name(name: str) -> tuple[str, str, str]:
    """Split 'SMITH JOHN' or 'SMITH, JOHN DOE' into (first, last, middle).

    Accepted formats:
    - 'Smith, John Doe' -> last=Smith, first=John, middle=Doe
    - 'SMITH JOHN DOE' -> last=SMITH, first=JOHN, middle=DOE

    The legacy workbook format is surname-first when there is no comma.
    """
    name = (name or "").strip()
    if not name:
        return "", "", ""
    if "," in name:
        parts = [p.strip() for p in name.split(",", 1)]
        last, rest = parts[0], parts[1] if len(parts) > 1 else ""
    else:
        parts = name.split()
        last, rest = parts[0], " ".join(parts[1:])
    first_parts = rest.split(maxsplit=1)
    first = first_parts[0] if first_parts else ""
    middle = first_parts[1] if len(first_parts) > 1 else ""
    return first.title(), last.title(), middle.title()


def _normalise_name(name: str) -> str:
    return " ".join(name.lower().split()) if name else ""


def _upsert_scores(
    row: ParsedRow,
    student_pks: Dict[str, int],
    subjects_by_raw: Dict[str, Subject],
    term: str,
    academic_year: str,
    counts: dict,
    job: ImportJob,
) -> None:
    """Insert/update SubjectScore rows for every (student, subject) pair."""
    for stu in row.students:
        student_pk = student_pks.get(stu.student_name.strip())
        if not student_pk:
            continue
        for raw_name, (cw, hw, fa, sa, exam) in stu.scores.items():
            subj = subjects_by_raw.get(raw_name)
            if not subj:
                continue
            score, created = SubjectScore.objects.update_or_create(
                student_id=student_pk,
                subject=subj,
                term=term,
                academic_year=academic_year,
                defaults={
                    "classwork": Decimal(str(cw)),
                    "homework": Decimal(str(hw)),
                    "first_assessment": Decimal(str(fa)),
                    "second_assessment": Decimal(str(sa)),
                    "exam_score": Decimal(str(exam)),
                    "import_job": job,
                },
            )
            if created:
                counts["created"] += 1
            else:
                counts["updated"] += 1


def _persist_issues(
    job: ImportJob,
    validation: ValidationResult,
    decisions: Dict[str, Decision],
) -> int:
    """Write ValidationIssue rows. Returns the count."""
    count = 0
    for issue in validation.auto_fixes + validation.suggestions + validation.blocks:
        dec = decisions.get(issue.raw_value)
        if dec is not None:
            user_decision = "accepted" if dec.accepted else "rejected"
            if dec.chosen_value and dec.chosen_value != issue.suggested_value:
                user_decision = "edited"
        else:
            user_decision = "auto" if issue.severity == Severity.AUTO else "accepted"

        ValidationIssue.objects.create(
            import_job=job,
            kind=issue.kind,
            raw_value=issue.raw_value,
            suggested_value=issue.suggested_value,
            confidence=Decimal(str(issue.confidence)),
            user_decision=user_decision,
        )
        count += 1
    return count