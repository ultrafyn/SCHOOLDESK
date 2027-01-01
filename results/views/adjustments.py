"""Per-student report-card adjustments (manual overrides).

A form master can override any auto-computed value on a student's report
card before printing or PDF export:
    - Per subject: grade letter, subject position
    - Overall: form master remark, principal remark

The Adjustments screen is a separate URL flow:
    /students/<id>/adjustments/         list all overrides for the student
    /students/<id>/adjustments/new/     create an override
    /students/<id>/adjustments/<pk>/    edit an override
    /students/<id>/adjustments/<pk>/delete/  delete an override
"""
from __future__ import annotations

from typing import Optional

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from results.models import (
    ADJUSTMENT_KIND_CHOICES,
    ReportCardAdjustment,
    School,
    Student,
    Subject,
    TERM_CHOICES,
)


# Per-kind value validation ----------------------------------------------------

_GRADE_KINDS = {"grade"}
_POSITION_KINDS = {"position"}
_REMARK_KINDS = {"form_master_remark", "principal_remark"}

_VALID_GRADES = {"A", "B", "C", "D", "E"}


def _validate_value(kind: str, value: str) -> Optional[str]:
    """Return an error message if `value` is invalid for `kind`, else None."""
    v = (value or "").strip()
    if kind in _GRADE_KINDS:
        if v.upper() not in _VALID_GRADES:
            return f"Grade must be one of A, B, C, D, E (got {value!r})."
        return None
    if kind in _POSITION_KINDS:
        try:
            n = int(v)
            if n < 1:
                return f"Position must be a positive integer (got {v})."
        except (TypeError, ValueError):
            return f"Position must be an integer (got {value!r})."
        return None
    if kind in _REMARK_KINDS:
        if not v:
            return "Remark cannot be empty."
        return None
    return f"Unknown adjustment kind {kind!r}."


# Views -----------------------------------------------------------------------

def _normalize_term(raw_term: str, school: School) -> str:
    """Adjustments are stored against `1`/`2`/`3` only. `cumulative` (URL
    token used by the report-card view) maps to the school's current term
    so the adjustments list always shows the same term the user just left
    the report card on.
    """
    if raw_term in ("1", "2", "3"):
        return raw_term
    return school.term


def adjustment_list(request: HttpRequest, student_id: int) -> HttpResponse:
    """List every override currently set on this student's report card."""
    student = get_object_or_404(Student, pk=student_id)
    school = School.get_solo()
    term = _normalize_term(request.GET.get("term") or "", school)
    year = request.GET.get("academic_year") or school.academic_year

    adjustments = ReportCardAdjustment.objects.filter(
        student=student, term=term, academic_year=year
    ).select_related("subject").order_by("subject_id", "kind")

    return render(request, "adjustments/list.html", {
        "student": student,
        "school": school,
        "term": term,
        "academic_year": year,
        "term_choices": TERM_CHOICES,
        "adjustments": adjustments,
        "subjects": Subject.objects.all().order_by("name"),
        "kind_choices": ADJUSTMENT_KIND_CHOICES,
    })


def adjustment_edit(request: HttpRequest, student_id: int, pk: Optional[int] = None) -> HttpResponse:
    """Create or edit a single override."""
    student = get_object_or_404(Student, pk=student_id)
    school = School.get_solo()
    term = _normalize_term(request.GET.get("term") or "", school)
    year = request.GET.get("academic_year") or school.academic_year

    if pk is None:
        adj = ReportCardAdjustment(
            student=student, term=term, academic_year=year,
            subject=None, kind="grade", value="",
        )
        # Prefill from query string if present (so the "new" link can suggest kind+subject)
        if request.method == "GET":
            qs_kind = request.GET.get("kind")
            if qs_kind in dict(ADJUSTMENT_KIND_CHOICES):
                adj.kind = qs_kind
            qs_subject = request.GET.get("subject")
            if qs_subject:
                try:
                    adj.subject = Subject.objects.get(pk=int(qs_subject))
                except (ValueError, Subject.DoesNotExist):
                    pass
    else:
        adj = get_object_or_404(ReportCardAdjustment, pk=pk, student=student)

    if request.method == "POST":
        kind = request.POST.get("kind", "").strip()
        if kind not in dict(ADJUSTMENT_KIND_CHOICES):
            messages.error(request, f"Unknown adjustment kind {kind!r}.")
            return redirect(request.path)
        subj_pk = request.POST.get("subject")
        subject: Optional[Subject] = None
        if subj_pk:
            try:
                subject = Subject.objects.get(pk=int(subj_pk))
            except (ValueError, Subject.DoesNotExist):
                subject = None
        # Subject is required for grade/position; not for remarks.
        if kind in _GRADE_KINDS | _POSITION_KINDS and subject is None:
            messages.error(request, "A subject is required for grade and position adjustments.")
            return redirect(request.path)

        value = request.POST.get("value", "")
        err = _validate_value(kind, value)
        if err:
            messages.error(request, err)
            return redirect(request.path)

        try:
            adj.student = student
            adj.subject = subject
            adj.term = term
            adj.academic_year = year
            adj.kind = kind
            adj.value = value.strip()
            adj.save()
            messages.success(request, f"Saved adjustment ({kind}).")
        except ValidationError as e:
            messages.error(request, f"Could not save: {e}")
            return redirect(request.path)
        return redirect("results:adjustment_list", student_id=student.id)

    return render(request, "adjustments/edit.html", {
        "student": student,
        "school": school,
        "term": term,
        "academic_year": year,
        "adjustment": adj,
        "subjects": Subject.objects.all().order_by("name"),
        "kind_choices": ADJUSTMENT_KIND_CHOICES,
    })


@require_POST
def adjustment_delete(request: HttpRequest, student_id: int, pk: int) -> HttpResponse:
    """Delete an override."""
    ReportCardAdjustment.objects.filter(pk=pk, student_id=student_id).delete()
    messages.success(request, "Adjustment deleted.")
    return redirect("results:adjustment_list", student_id=student_id)