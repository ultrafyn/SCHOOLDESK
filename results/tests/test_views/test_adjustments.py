"""Tests for the per-student adjustments screen."""
from __future__ import annotations

import pytest

from results.models import ReportCardAdjustment
from results.tests.factories import make_student, make_subject


@pytest.mark.django_db
def test_list_shows_existing_adjustments(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    math = make_subject("Mathematics")
    ReportCardAdjustment.objects.create(
        student=stu, subject=math, term="1", academic_year="2024/2025",
        kind="grade", value="A",
    )
    resp = client.get(f"/students/{stu.pk}/adjustments/")
    assert resp.status_code == 200
    assert b"Ada" in resp.content
    assert b"grade" in resp.content
    assert b">A<" in resp.content or b"A</code>" in resp.content


@pytest.mark.django_db
def test_create_grade_adjustment(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    math = make_subject("Mathematics")
    resp = client.post(
        f"/students/{stu.pk}/adjustments/new/?term=1&academic_year=2024/2025",
        {"kind": "grade", "subject": str(math.pk), "value": "A"},
    )
    assert resp.status_code == 302  # redirect after save
    assert ReportCardAdjustment.objects.filter(student=stu, kind="grade", value="A").exists()


@pytest.mark.django_db
def test_create_position_adjustment(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    math = make_subject("Mathematics")
    resp = client.post(
        f"/students/{stu.pk}/adjustments/new/?term=1&academic_year=2024/2025",
        {"kind": "position", "subject": str(math.pk), "value": "3"},
    )
    assert resp.status_code == 302
    assert ReportCardAdjustment.objects.filter(student=stu, kind="position", value="3").exists()


@pytest.mark.django_db
def test_create_remark_adjustment_without_subject(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    resp = client.post(
        f"/students/{stu.pk}/adjustments/new/?term=1&academic_year=2024/2025",
        {"kind": "form_master_remark", "subject": "", "value": "Great job this term."},
    )
    assert resp.status_code == 302
    assert ReportCardAdjustment.objects.filter(
        student=stu, kind="form_master_remark", subject__isnull=True
    ).exists()


@pytest.mark.django_db
def test_invalid_grade_value_rejected(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    math = make_subject("Mathematics")
    resp = client.post(
        f"/students/{stu.pk}/adjustments/new/?term=1&academic_year=2024/2025",
        {"kind": "grade", "subject": str(math.pk), "value": "Z"},  # Z is not A-E
    )
    # Should redirect back with an error message (not save)
    assert ReportCardAdjustment.objects.count() == 0


@pytest.mark.django_db
def test_invalid_position_value_rejected(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    math = make_subject("Mathematics")
    resp = client.post(
        f"/students/{stu.pk}/adjustments/new/?term=1&academic_year=2024/2025",
        {"kind": "position", "subject": str(math.pk), "value": "abc"},  # not int
    )
    assert ReportCardAdjustment.objects.count() == 0


@pytest.mark.django_db
def test_grade_adjustment_requires_subject(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    resp = client.post(
        f"/students/{stu.pk}/adjustments/new/?term=1&academic_year=2024/2025",
        {"kind": "grade", "subject": "", "value": "A"},
    )
    assert ReportCardAdjustment.objects.count() == 0


@pytest.mark.django_db
def test_delete_adjustment(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    adj = ReportCardAdjustment.objects.create(
        student=stu, subject=None, term="1", academic_year="2024/2025",
        kind="principal_remark", value="Excellent!",
    )
    resp = client.post(
        f"/students/{stu.pk}/adjustments/{adj.pk}/delete/?term=1&academic_year=2024/2025",
    )
    assert resp.status_code == 302
    assert not ReportCardAdjustment.objects.filter(pk=adj.pk).exists()


@pytest.mark.django_db
def test_edit_existing_adjustment(client, db):
    stu = make_student("Ada", "Lovelace", admission_no="LOVELACE-ADA-0001")
    math = make_subject("Mathematics")
    adj = ReportCardAdjustment.objects.create(
        student=stu, subject=math, term="1", academic_year="2024/2025",
        kind="grade", value="A",
    )
    resp = client.post(
        f"/students/{stu.pk}/adjustments/{adj.pk}/?term=1&academic_year=2024/2025",
        {"kind": "grade", "subject": str(math.pk), "value": "B"},
    )
    assert resp.status_code == 302
    adj.refresh_from_db()
    assert adj.value == "B"