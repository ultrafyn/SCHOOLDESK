"""Tests for the new ReportCardAdjustment model."""
from __future__ import annotations

import pytest
from django.db import IntegrityError

from results.models import ReportCardAdjustment, Subject
from results.tests.factories import make_student, make_subject


@pytest.mark.django_db
def test_create_adjustment_overall_remark():
    stu = make_student()
    adj = ReportCardAdjustment.objects.create(
        student=stu,
        subject=None,
        term="1",
        academic_year="2024/2025",
        kind="form_master_remark",
        value="Excellent result this term.",
    )
    assert str(adj) == f"{stu} / OVERALL / form_master_remark = 'Excellent result this term.'"
    assert adj.subject is None


@pytest.mark.django_db
def test_create_adjustment_per_subject_grade():
    stu = make_student()
    subj = make_subject("Mathematics")
    adj = ReportCardAdjustment.objects.create(
        student=stu, subject=subj, term="1", academic_year="2024/2025",
        kind="grade", value="A",
    )
    assert adj.subject == subj
    assert adj.kind == "grade"
    assert adj.value == "A"


@pytest.mark.django_db
def test_unique_constraint_one_per_kind():
    stu = make_student()
    subj = make_subject()
    ReportCardAdjustment.objects.create(
        student=stu, subject=subj, term="1", academic_year="2024/2025",
        kind="grade", value="A",
    )
    with pytest.raises(IntegrityError):
        ReportCardAdjustment.objects.create(
            student=stu, subject=subj, term="1", academic_year="2024/2025",
            kind="grade", value="B",  # same key, different value
        )


@pytest.mark.django_db
def test_cascade_delete_with_student():
    stu = make_student()
    ReportCardAdjustment.objects.create(
        student=stu, subject=None, term="1", academic_year="2024/2025",
        kind="principal_remark", value="Great job.",
    )
    assert ReportCardAdjustment.objects.count() == 1
    stu.delete()
    assert ReportCardAdjustment.objects.count() == 0


@pytest.mark.django_db
def test_cascade_delete_with_subject():
    stu = make_student()
    subj = make_subject()
    ReportCardAdjustment.objects.create(
        student=stu, subject=subj, term="1", academic_year="2024/2025",
        kind="position", value="3",
    )
    assert ReportCardAdjustment.objects.count() == 1
    subj.delete()
    assert ReportCardAdjustment.objects.count() == 0


@pytest.mark.django_db
def test_different_kinds_for_same_subject_coexist():
    """A subject can have separate grade and position adjustments."""
    stu = make_student()
    subj = make_subject()
    ReportCardAdjustment.objects.create(
        student=stu, subject=subj, term="1", academic_year="2024/2025",
        kind="grade", value="A",
    )
    ReportCardAdjustment.objects.create(
        student=stu, subject=subj, term="1", academic_year="2024/2025",
        kind="position", value="3",
    )
    assert ReportCardAdjustment.objects.count() == 2


@pytest.mark.django_db
def test_different_terms_for_same_key_coexist():
    """The same (student, subject, kind) for different terms is allowed."""
    stu = make_student()
    subj = make_subject()
    ReportCardAdjustment.objects.create(
        student=stu, subject=subj, term="1", academic_year="2024/2025",
        kind="grade", value="A",
    )
    ReportCardAdjustment.objects.create(
        student=stu, subject=subj, term="2", academic_year="2024/2025",
        kind="grade", value="B",
    )
    assert ReportCardAdjustment.objects.count() == 2