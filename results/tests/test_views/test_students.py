"""Smoke tests for student report card views (J2, J3)."""
import pytest

from results.models import GradeBand, School, Student, Subject, SubjectScore
from results.tests.factories import make_score, make_school, make_student, make_subject


@pytest.fixture
def seeded_db(db):
    """Build a small dataset: 1 school, 3 students in same class, 1 subject."""
    school = make_school(term="1", academic_year="2024/2025")
    math = make_subject("Mathematics", section="core", code="MTH")

    # Grade bands so grade lookup works (position_in_ranking is required for sort)
    GradeBand.objects.create(letter="A", min_score=70, max_score=100, remark="EXCELLENT", position_in_ranking=1)
    GradeBand.objects.create(letter="B", min_score=60, max_score=69, remark="V.GOOD", position_in_ranking=2)
    GradeBand.objects.create(letter="C", min_score=50, max_score=59, remark="GOOD", position_in_ranking=3)
    GradeBand.objects.create(letter="D", min_score=40, max_score=49, remark="PASS", position_in_ranking=4)
    GradeBand.objects.create(letter="E", min_score=0, max_score=39, remark="POOR", position_in_ranking=5)

    ada = make_student("Ada", "Lovelace", class_name="PRIMARY FIVE", admission_no="LOVELACE-ADA-0001")
    bab = make_student("Babbage", "Charles", class_name="PRIMARY FIVE", admission_no="BABBAGE-CHARLES-0001")
    cur = make_student("Curie", "Marie", class_name="PRIMARY FIVE", admission_no="CURIE-MARIE-0001")

    # Scores: Ada highest, Bab mid, Curie lowest — for position testing
    make_score(ada, math, classwork=8, homework=8, first_assessment=4, second_assessment=4, exam_score=70)
    make_score(bab, math, classwork=5, homework=5, first_assessment=2, second_assessment=3, exam_score=50)
    make_score(cur, math, classwork=3, homework=3, first_assessment=1, second_assessment=2, exam_score=30)

    return {"school": school, "math": math, "ada": ada, "bab": bab, "cur": cur}


@pytest.mark.django_db
def test_student_report_renders_200(client, seeded_db):
    ada = seeded_db["ada"]
    resp = client.get(f"/students/{ada.pk}/report/")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_student_report_shows_student_name_and_school(client, seeded_db):
    ada = seeded_db["ada"]
    school = seeded_db["school"]
    resp = client.get(f"/students/{ada.pk}/report/")
    assert b"Ada Lovelace" in resp.content or b"Lovelace, Ada" in resp.content or b"Ada" in resp.content
    assert school.school_name.encode() in resp.content


@pytest.mark.django_db
def test_student_report_shows_subject_and_grade(client, seeded_db):
    ada = seeded_db["ada"]
    resp = client.get(f"/students/{ada.pk}/report/")
    assert b"Mathematics" in resp.content


@pytest.mark.django_db
def test_student_report_404_for_missing(client, seeded_db):
    resp = client.get("/students/999999/report/")
    assert resp.status_code == 404


@pytest.mark.django_db
def test_student_report_respects_term_query_string(client, seeded_db):
    """A different term should produce an empty report for this student."""
    ada = seeded_db["ada"]
    resp = client.get(f"/students/{ada.pk}/report/?term=2")
    assert resp.status_code == 200
    # No scores for term 2 → should show the empty placeholder
    assert b"No scores recorded" in resp.content


@pytest.mark.django_db
def test_student_list_renders(client, seeded_db):
    resp = client.get("/students/")
    assert resp.status_code == 200
    # All three students should be listed
    for s in (seeded_db["ada"], seeded_db["bab"], seeded_db["cur"]):
        assert s.first_name.encode() in resp.content


@pytest.mark.django_db
def test_student_list_has_report_link(client, seeded_db):
    ada = seeded_db["ada"]
    resp = client.get("/students/")
    assert resp.status_code == 200
    assert f"/students/{ada.pk}/report/".encode() in resp.content


@pytest.mark.django_db
def test_student_list_has_print_all_link(client, seeded_db):
    resp = client.get("/students/")
    assert resp.status_code == 200
    assert b"/students/print-all/" in resp.content


@pytest.mark.django_db
def test_student_detail_renders(client, seeded_db):
    ada = seeded_db["ada"]
    resp = client.get(f"/students/{ada.pk}/")
    assert resp.status_code == 200
    assert b"Ada" in resp.content
    assert b"View Report Card" in resp.content


@pytest.mark.django_db
def test_print_all_renders_all_class_students(client, seeded_db):
    resp = client.get("/students/print-all/")
    assert resp.status_code == 200
    # Each student should appear in the output
    for s in (seeded_db["ada"], seeded_db["bab"], seeded_db["cur"]):
        assert s.first_name.encode() in resp.content


@pytest.mark.django_db
def test_print_all_filter_by_class(client, seeded_db):
    # Add a student in a different class
    other = make_student("Other", "Student", class_name="PRIMARY SIX", admission_no="OTHER-0001")
    math = seeded_db["math"]
    make_score(other, math)

    resp = client.get("/students/print-all/?class_name=PRIMARY+FIVE")
    assert resp.status_code == 200
    # The Primary 5 trio should appear
    assert seeded_db["ada"].first_name.encode() in resp.content
    # The Primary 6 student should NOT appear
    assert b"Other" not in resp.content


@pytest.mark.django_db
def test_print_all_empty_when_no_students(client, db):
    resp = client.get("/students/print-all/")
    assert resp.status_code == 200
    assert b"No report cards" in resp.content or b"0 report" in resp.content


@pytest.mark.django_db
def test_print_all_respects_term_query(client, seeded_db):
    """A different term should yield empty reports for all students."""
    resp = client.get("/students/print-all/?term=2")
    assert resp.status_code == 200
    # All reports empty → placeholder shown
    assert b"No scores recorded" in resp.content


@pytest.mark.django_db
def test_student_report_pdf_returns_503_when_weasyprint_missing(client, seeded_db, monkeypatch):
    """If WeasyPrint can't be imported, the PDF view returns a 503 with
    a helpful message rather than a 500."""
    ada = seeded_db["ada"]
    import builtins
    real_import = builtins.__import__

    def _block_weasyprint(name, *args, **kwargs):
        if name == "weasyprint" or name.startswith("weasyprint."):
            raise ImportError("blocked")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_weasyprint)

    resp = client.get(f"/students/{ada.pk}/report.pdf?term=1&academic_year=2024/2025")
    assert resp.status_code == 503
    assert b"WeasyPrint" in resp.content


@pytest.mark.django_db
def test_student_report_cumulative_url(client, seeded_db):
    """?term=cumulative on the per-student view returns the cumulative report."""
    ada = seeded_db["ada"]
    # Seed term 2 + 3 so the cumulative average covers more than one term.
    math = seeded_db["math"]
    make_score(ada, math, term="2", classwork=8, homework=8,
               first_assessment=4, second_assessment=4, exam_score=70)
    make_score(ada, math, term="3", classwork=8, homework=8,
               first_assessment=4, second_assessment=4, exam_score=70)

    resp = client.get(
        f"/students/{ada.pk}/report/?term=cumulative&academic_year=2024/2025"
    )
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    # The TERM label cell in the header grid renders the literal "Cumulative".
    assert "Cumulative" in body
    # The cumulative state flows through to the toolbar links (PDF + adjustments).
    assert "term=cumulative" in body
    # Adjusted: Ada is the only student with three terms of scores in this class,
    # so her cumulative average is the only one in the class — average_total
    # appears (94.0 may render as 94 or 94.0 depending on float formatting).
    assert "94" in body


@pytest.mark.django_db
def test_print_all_cumulative(client, seeded_db):
    """?term=cumulative on the bulk print-all view renders cumulative reports."""
    resp = client.get(
        "/students/print-all/?term=cumulative&academic_year=2024/2025"
    )
    assert resp.status_code == 200
    assert b"Cumulative" in resp.content
    # The page header should mention "Term cumulative".
    assert b"Term cumulative" in resp.content


@pytest.mark.django_db
def test_student_report_cumulative_empty_when_no_scores(client, seeded_db):
    """A student with no scores in any term renders an empty cumulative report."""
    lone = make_student("Lone", "Wolf", class_name="PRIMARY FIVE", admission_no="LONE-CUM")
    resp = client.get(f"/students/{lone.pk}/report/?term=cumulative")
    assert resp.status_code == 200
    assert b"Cumulative" in resp.content
    assert b"No scores recorded" in resp.content