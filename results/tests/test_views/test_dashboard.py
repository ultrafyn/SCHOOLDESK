"""Tests for the dashboard / home page class grid."""
import pytest

from results.constants import SCHOOL_CLASSES
from results.models import SubjectScore, Subject, ImportJob, Student
from results.tests.factories import make_student, make_subject


@pytest.mark.django_db
def test_home_lists_all_school_classes(client):
    resp = client.get("/")
    assert resp.status_code == 200
    for c in SCHOOL_CLASSES:
        # The class is shown either as a URL token (urlencode → %20 for space)
        # or as a title-cased display label.
        token = c.replace(" ", "%20")
        label = c.title()
        assert (
            f"class_name={token}".encode() in resp.content
            or label.encode() in resp.content
        ), f"class {c!r} not on home page"


@pytest.mark.django_db
def test_home_shows_zero_students_per_class_when_empty(client):
    """A fresh DB shows '0 students' for every class tile."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"0 students" in resp.content


@pytest.mark.django_db
def test_home_counts_students_per_class(client):
    make_student("Ada", "Lovelace", class_name="MIDDLE BASIC FIVE", admission_no="L-001")
    make_student("Bab", "Babbage", class_name="MIDDLE BASIC FIVE", admission_no="B-001")
    make_student("Cur", "Curie", class_name="MIDDLE BASIC SIX", admission_no="C-001")
    resp = client.get("/")
    assert resp.status_code == 200
    # The MIDDLE BASIC FIVE tile should report "2 students".
    assert b"2 students" in resp.content
    assert b"1 student" in resp.content  # MIDDLE BASIC SIX


@pytest.mark.django_db
def test_home_class_tile_links_route_to_class_filter(client):
    """Every class tile has Upload / Print / View links scoped to that class."""
    resp = client.get("/")
    assert resp.status_code == 200
    # urlencode uses %20 (not +) for spaces in HTML attribute contexts.
    for c in SCHOOL_CLASSES:
        token = c.replace(" ", "%20")
        assert (
            f"class_name={token}".encode() in resp.content
        ), f"no Upload/Print link found for {c}"


@pytest.mark.django_db
def test_delete_import_record_via_post(client):
    from django.urls import reverse

    job = ImportJob.objects.create(source_filename="to_delete.xlsx", student_count=1, score_count=1)
    assert ImportJob.objects.filter(pk=job.pk).exists()

    resp = client.post(reverse("results:delete_import", args=[job.pk]), follow=True)
    assert resp.status_code == 200
    assert not ImportJob.objects.filter(pk=job.pk).exists()


@pytest.mark.django_db
def test_delete_import_removes_imported_scores_and_students(client):
    from django.urls import reverse

    job = ImportJob.objects.create(source_filename="to_delete.xlsx", student_count=1, score_count=1)
    subj = make_subject("MATHEMATICS")
    student = make_student("Ada", "Lovelace", class_name="MIDDLE BASIC FIVE", admission_no="L-001")
    student.created_by_import_job = job
    student.save(update_fields=["created_by_import_job"])
    score = SubjectScore.objects.create(
        student=student,
        subject=subj,
        term="1",
        academic_year="2024/2025",
        classwork="5",
        homework="5",
        first_assessment="2",
        second_assessment="3",
        exam_score="40",
        import_job=job,
    )

    resp = client.post(reverse("results:delete_import", args=[job.pk]), follow=True)
    assert resp.status_code == 200
    assert not ImportJob.objects.filter(pk=job.pk).exists()
    assert not SubjectScore.objects.filter(pk=score.pk).exists()
    assert not Student.objects.filter(pk=student.pk).exists()
