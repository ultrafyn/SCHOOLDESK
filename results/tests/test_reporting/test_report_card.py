"""Tests for the report-card builder with the new 4-component rubric +
adjustment overrides."""
from __future__ import annotations

import pytest

from results.models import GradeBand, ReportCardAdjustment
from results.services.reporting.report_card import build_report
from results.tests.factories import make_score, make_school, make_student, make_subject


@pytest.fixture
def report_db(db):
    school = make_school(term="1", academic_year="2024/2025")
    GradeBand.objects.create(letter="A", min_score=70, max_score=100, remark="EXCELLENT", position_in_ranking=1)
    GradeBand.objects.create(letter="B", min_score=60, max_score=69, remark="V.GOOD", position_in_ranking=2)
    GradeBand.objects.create(letter="C", min_score=50, max_score=59, remark="GOOD", position_in_ranking=3)
    GradeBand.objects.create(letter="D", min_score=40, max_score=49, remark="PASS", position_in_ranking=4)
    GradeBand.objects.create(letter="E", min_score=0, max_score=39, remark="POOR", position_in_ranking=5)

    math = make_subject("Mathematics", section="core", code="MTH")
    ada = make_student("Ada", "Lovelace", class_name="PRIMARY FIVE", admission_no="LOVELACE-ADA-0001")
    bab = make_student("Babbage", "Charles", class_name="PRIMARY FIVE", admission_no="BABBAGE-CHARLES-0001")
    cur = make_student("Curie", "Marie", class_name="PRIMARY FIVE", admission_no="CURIE-MARIE-0001")

    # Ada: cw=8+hw=8+fa=4+sa=4 = 24, exam=70 → total=94 → grade=A
    make_score(ada, math, classwork=8, homework=8, first_assessment=4, second_assessment=4, exam_score=70)
    # Bab: cw=5+hw=5+fa=2+sa=3 = 15, exam=50 → total=65 → grade=B
    make_score(bab, math, classwork=5, homework=5, first_assessment=2, second_assessment=3, exam_score=50)
    # Curie: cw=3+hw=3+fa=1+sa=2 = 9, exam=30 → total=39 → grade=E
    make_score(cur, math, classwork=3, homework=3, first_assessment=1, second_assessment=2, exam_score=30)

    return {"school": school, "math": math, "ada": ada, "bab": bab, "cur": cur}


@pytest.mark.django_db
def test_build_report_basic_shape(report_db):
    ada = report_db["ada"]
    report = build_report(ada, term="1", academic_year="2024/2025")
    assert report["student"] == ada
    assert len(report["subjects"]) == 1
    s = report["subjects"][0]
    assert s["subject_name"] == "Mathematics"
    assert s["classwork"] == 8
    assert s["homework"] == 8
    assert s["first_assessment"] == 4
    assert s["second_assessment"] == 4
    assert s["exam"] == 70
    assert s["total"] == 94
    assert s["grade"] == "A"
    assert s["mid_term_drills_obtainable"] == 30
    assert s["exams_obtainable"] == 70


@pytest.mark.django_db
def test_build_report_max_total_is_dynamic(report_db):
    ada = report_db["ada"]
    report = build_report(ada, term="1", academic_year="2024/2025")
    # 1 subject × 100 = 100
    assert report["max_total"] == 100


@pytest.mark.django_db
def test_build_report_subject_position_competition_rank(report_db):
    ada = report_db["ada"]  # 94
    bab = report_db["bab"]  # 65
    cur = report_db["cur"]  # 39
    for stu, expected_pos in [(ada, 1), (bab, 2), (cur, 3)]:
        report = build_report(stu, term="1", academic_year="2024/2025")
        assert report["subjects"][0]["position_in_class"] == expected_pos


@pytest.mark.django_db
def test_build_report_grade_override_flips_letter(report_db):
    ada = report_db["ada"]  # auto grade = A
    ReportCardAdjustment.objects.create(
        student=ada, subject=report_db["math"], term="1", academic_year="2024/2025",
        kind="grade", value="E",
    )
    report = build_report(ada, term="1", academic_year="2024/2025")
    assert report["subjects"][0]["grade"] == "E"


@pytest.mark.django_db
def test_build_report_position_override_flips_position(report_db):
    ada = report_db["ada"]  # auto position = 1
    ReportCardAdjustment.objects.create(
        student=ada, subject=report_db["math"], term="1", academic_year="2024/2025",
        kind="position", value="2",
    )
    report = build_report(ada, term="1", academic_year="2024/2025")
    assert report["subjects"][0]["position_in_class"] == 2


@pytest.mark.django_db
def test_build_report_form_master_remark_override(report_db):
    ada = report_db["ada"]
    ReportCardAdjustment.objects.create(
        student=ada, subject=None, term="1", academic_year="2024/2025",
        kind="form_master_remark", value="Custom remark here.",
    )
    report = build_report(ada, term="1", academic_year="2024/2025")
    assert report["form_master_remark"] == "Custom remark here."


@pytest.mark.django_db
def test_build_report_header_meta_from_school(report_db):
    from datetime import date
    school = report_db["school"]
    school.term_ending_date = date(2025, 12, 15)
    school.next_term_begins = date(2026, 1, 12)
    school.average_age_of_class = 10.5
    school.no_of_pupils_in_class = 25
    school.save()

    report = build_report(report_db["ada"], term="1", academic_year="2024/2025")
    assert report["term_ending_date"] == date(2025, 12, 15)
    assert report["next_term_begins"] == date(2026, 1, 12)
    assert report["average_age_of_class"] == 10.5
    assert report["no_of_pupils_in_class"] == 25


@pytest.mark.django_db
def test_build_report_header_meta_falls_through_when_blank(report_db):
    """When School's header-meta fields are blank, the report falls back
    to live computation (count + DOB average)."""
    school = report_db["school"]
    school.average_age_of_class = None
    school.no_of_pupils_in_class = None
    school.save()

    report = build_report(report_db["ada"], term="1", academic_year="2024/2025")
    # 3 students in Primary 5
    assert report["no_of_pupils_in_class"] == 3


@pytest.mark.django_db
def test_class_profile_average_age_overrides_school(report_db):
    """Per-class override beats School.average_age_of_class on the report."""
    from results.models import ClassProfile
    school = report_db["school"]
    school.average_age_of_class = 8.0
    school.save()
    ClassProfile.objects.update_or_create(
        class_name="PRIMARY FIVE",
        defaults={"average_age_of_class": 10.5},
    )

    report = build_report(report_db["ada"], term="1", academic_year="2024/2025")
    assert float(report["average_age_of_class"]) == 10.5


@pytest.mark.django_db
def test_class_profile_blank_falls_through_to_school(report_db):
    """A ClassProfile row with average_age_of_class=NULL falls through to
    the School-level value (the existing global default)."""
    from results.models import ClassProfile
    school = report_db["school"]
    school.average_age_of_class = 9.0
    school.save()
    ClassProfile.objects.update_or_create(
        class_name="PRIMARY FIVE",
        defaults={"average_age_of_class": None},
    )

    report = build_report(report_db["ada"], term="1", academic_year="2024/2025")
    assert float(report["average_age_of_class"]) == 9.0


@pytest.mark.django_db
def test_build_report_empty_when_no_scores(db):
    from results.models import School
    School.get_solo()
    stu = make_student("Lone", "Wolf", admission_no="LONE-001")
    report = build_report(stu, term="1", academic_year="2024/2025")
    assert report["subjects"] == []
    assert report["total"] == 0
    assert report["max_total"] == 0