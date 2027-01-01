"""Sanity tests for the data model."""
from decimal import Decimal

import pytest
from django.db import IntegrityError

from results.models import School, Student, Subject, SubjectScore
from results.tests.factories import make_score, make_student, make_subject


@pytest.mark.django_db
def test_school_singleton_helper():
    s = School.get_solo()
    assert s.pk == 1
    s2 = School.get_solo()
    assert s.pk == s2.pk


@pytest.mark.django_db
def test_student_full_name_includes_middle_when_present():
    s = make_student("Ada", "Lovelace", middle_name="Bryant")
    assert s.full_name == "Ada Bryant Lovelace"


@pytest.mark.django_db
def test_student_full_name_without_middle():
    s = make_student("Ada", "Lovelace")
    assert s.full_name == "Ada Lovelace"


@pytest.mark.django_db
def test_subject_score_total_and_ca_computed():
    stu = make_student()
    sub = make_subject()
    score = make_score(
        stu, sub,
        classwork="6", homework="7", first_assessment="2", second_assessment="3",
        exam_score="60",
    )
    assert score.total_ca == Decimal("18")
    assert score.total == Decimal("78")


@pytest.mark.django_db
def test_unique_constraint_per_student_subject_term_year():
    stu = make_student()
    sub = make_subject()
    make_score(stu, sub)
    with pytest.raises(IntegrityError):
        make_score(stu, sub)


@pytest.mark.django_db
def test_exam_score_out_of_range_caught_by_full_clean():
    """DB-level CHECK constraints are not used (see model docstring).
    Range enforcement lives in the parser and validator. We sanity-check
    that the model's clean() hook fires when explicitly invoked."""
    from django.core.exceptions import ValidationError
    stu = make_student()
    sub = make_subject()
    bad = SubjectScore(
        student=stu,
        subject=sub,
        term="1",
        academic_year="2024/2025",
        classwork=Decimal("5"),
        homework=Decimal("5"),
        first_assessment=Decimal("2"),
        second_assessment=Decimal("3"),
        exam_score=Decimal("80"),  # > 70
    )
    with pytest.raises(ValidationError):
        bad.full_clean()


@pytest.mark.django_db
def test_classwork_out_of_range_caught_by_full_clean():
    from django.core.exceptions import ValidationError
    stu = make_student()
    sub = make_subject()
    bad = SubjectScore(
        student=stu,
        subject=sub,
        term="1",
        academic_year="2024/2025",
        classwork=Decimal("11"),  # > 10
        homework=Decimal("5"),
        first_assessment=Decimal("2"),
        second_assessment=Decimal("3"),
        exam_score=Decimal("60"),
    )
    with pytest.raises(ValidationError) as excinfo:
        bad.full_clean()
    assert "classwork" in excinfo.value.message_dict


@pytest.mark.django_db
def test_second_assessment_out_of_range_caught_by_full_clean():
    from django.core.exceptions import ValidationError
    stu = make_student()
    sub = make_subject()
    bad = SubjectScore(
        student=stu,
        subject=sub,
        term="1",
        academic_year="2024/2025",
        classwork=Decimal("5"),
        homework=Decimal("5"),
        first_assessment=Decimal("2"),
        second_assessment=Decimal("6"),  # > 5
        exam_score=Decimal("60"),
    )
    with pytest.raises(ValidationError) as excinfo:
        bad.full_clean()
    assert "second_assessment" in excinfo.value.message_dict


@pytest.mark.django_db
def test_subject_name_unique():
    make_subject("Mathematics")
    with pytest.raises(IntegrityError):
        make_subject("Mathematics")
