"""Factory functions for building test fixtures.

Goal: keep tests fast and free of fixtures files. Each function returns
fresh ORM instances and is suitable for both pytest and management scripts.

Usage:
    from results.tests.factories import make_student, make_subject, make_score
    s = make_student("Ada", "Lovelace", class_name="Primary 5")
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

from results.constants import SCHOOL_NAME
from results.models import School, Student, Subject, SubjectScore


def make_school(**kwargs) -> School:
    defaults = {
        "school_name": SCHOOL_NAME,
        "motto": "Knowledge is power",
        "address": "1 Test Lane",
        "lga": "Test LGA",
        "term": "1",
        "academic_year": "2024/2025",
    }
    defaults.update(kwargs)
    return School.objects.create(**defaults)


def make_student(
    first_name: str = "Test",
    last_name: str = "Student",
    class_name: str = "PRIMARY FIVE",
    admission_no: Optional[str] = None,
    **kwargs,
) -> Student:
    if admission_no is None:
        admission_no = f"{last_name.upper()}-{first_name.upper()}-0001"
    return Student.objects.create(
        first_name=first_name,
        last_name=last_name,
        class_name=class_name,
        admission_no=admission_no,
        **kwargs,
    )


def make_subject(name: str = "Mathematics", section: str = "core", code: str = "MTH") -> Subject:
    return Subject.objects.create(name=name, code=code, section=section)


def make_score(
    student: Student,
    subject: Subject,
    *,
    term: str = "1",
    academic_year: str = "2024/2025",
    classwork="5",
    homework="5",
    first_assessment="2",
    second_assessment="3",
    exam_score="35",
) -> SubjectScore:
    """Create a SubjectScore row.

    Numeric fields accept str (legacy default) or any value coercible to
    Decimal (int, float, Decimal). Floats are accepted but the model
    field quantises them to 2 decimal places — pass str if you need exact
    2dp precision (e.g. "0.33" rather than 0.3333333).
    """
    return SubjectScore.objects.create(
        student=student,
        subject=subject,
        term=term,
        academic_year=academic_year,
        classwork=Decimal(classwork) if not isinstance(classwork, Decimal) else classwork,
        homework=Decimal(homework) if not isinstance(homework, Decimal) else homework,
        first_assessment=Decimal(first_assessment) if not isinstance(first_assessment, Decimal) else first_assessment,
        second_assessment=Decimal(second_assessment) if not isinstance(second_assessment, Decimal) else second_assessment,
        exam_score=Decimal(exam_score) if not isinstance(exam_score, Decimal) else exam_score,
    )
