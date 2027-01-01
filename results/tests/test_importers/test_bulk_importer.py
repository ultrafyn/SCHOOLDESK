"""Tests for the bulk importer."""
from pathlib import Path

import pytest
from django.db import connection

from results.models import ImportJob, Student, Subject, SubjectScore, ValidationIssue
from results.services.importers.bulk_importer import (
    Decision,
    ImportResult,
    bulk_import,
)
from results.services.parsers import parse
from results.services.validation.orchestrator import run
from results.tests.fixtures_builders import write_format_b


@pytest.mark.django_db
def test_happy_path_single_student(tmp_path: Path):
    p = write_format_b(
        tmp_path / "f.xlsx",
        subjects=("MATHEMATICS",),
        students=[
            {"name": "SMITH JOHN", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}},
        ],
    )
    parsed = parse(p)
    validation = run(parsed, catalog_names=["Mathematics"])
    result = bulk_import(
        parsed, validation, decisions={},
        term="1", academic_year="2024/2025",
        imported_by="tester", source_filename="f.xlsx",
    )
    assert result.ok, f"expected ok, got {result.error}"
    assert Student.objects.count() == 1
    assert Subject.objects.count() == 1
    assert SubjectScore.objects.count() == 1
    score = SubjectScore.objects.first()
    # Format B's CA=25 was split into the four rubric components.
    # Sum of cw+hw+fa+sa should equal 25 within ±0.04 rounding.
    ca_sum = float(score.classwork + score.homework + score.first_assessment + score.second_assessment)
    assert round(ca_sum, 2) == pytest.approx(25.0, abs=0.04)
    assert score.exam_score == 60 or score.exam_score == 60.00


@pytest.mark.django_db
def test_happy_path_100_students(tmp_path: Path):
    students = [
        {"name": f"STUDENT{i:03d}", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}}
        for i in range(100)
    ]
    p = write_format_b(tmp_path / "f.xlsx", subjects=("MATHEMATICS",), students=students)
    parsed = parse(p)
    validation = run(parsed, catalog_names=["Mathematics"])
    result = bulk_import(
        parsed, validation, decisions={},
        term="1", academic_year="2024/2025",
    )
    assert result.ok, result.error
    assert Student.objects.count() == 100
    assert SubjectScore.objects.count() == 100


@pytest.mark.django_db
def test_idempotent_reimport(tmp_path: Path):
    p = write_format_b(
        tmp_path / "f.xlsx",
        subjects=("MATHEMATICS",),
        students=[{"name": "SMITH JOHN", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}}],
    )
    parsed = parse(p)
    validation = run(parsed, catalog_names=["Mathematics"])

    r1 = bulk_import(parsed, validation, decisions={}, term="1", academic_year="2024/2025")
    r2 = bulk_import(parsed, validation, decisions={}, term="1", academic_year="2024/2025")
    assert r1.ok and r2.ok
    assert Student.objects.count() == 1
    assert SubjectScore.objects.count() == 1
    assert ImportJob.objects.count() == 2


@pytest.mark.django_db
def test_atomic_failure_rolls_back(tmp_path: Path, monkeypatch):
    """Inject a forced failure mid-import and verify NO partial data persists."""
    from results.services.importers import bulk_importer

    p = write_format_b(
        tmp_path / "f.xlsx",
        subjects=("MATHEMATICS",),
        students=[
            {"name": f"STUDENT{i:03d}", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}}}
            for i in range(100)
        ],
    )
    parsed = parse(p)
    validation = run(parsed, catalog_names=["Mathematics"])

    # Monkey-patch `SubjectScore.objects.update_or_create` so that the 50th
    # call raises. This is the deepest seam that still keeps the rest of the
    # bulk_import flow realistic.
    from results.models import SubjectScore
    original = SubjectScore.objects.update_or_create

    call_count = {"n": 0}
    def explode_after_50(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] >= 50:
            raise RuntimeError("simulated mid-import failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(SubjectScore.objects, "update_or_create", explode_after_50)

    result = bulk_import(parsed, validation, decisions={}, term="1", academic_year="2024/2025")
    assert not result.ok
    assert "simulated mid-import failure" in result.error
    # Critical: nothing was written.
    assert Student.objects.count() == 0
    assert SubjectScore.objects.count() == 0
    assert ImportJob.objects.count() == 0


@pytest.mark.django_db
def test_validation_issues_persisted(tmp_path: Path):
    p = write_format_b(
        tmp_path / "f.xlsx",
        subjects=("MATHEMATICS", "Xylophone Studies"),
        students=[
            {"name": "ALICE", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}, "Xylophone Studies": {"ca": 25, "ex": 60}}},
            {"name": "ALICEE", "scores": {"MATHEMATICS": {"ca": 25, "ex": 60}, "Xylophone Studies": {"ca": 25, "ex": 60}}},
        ],
    )
    parsed = parse(p)
    validation = run(parsed, catalog_names=["Mathematics"])
    result = bulk_import(
        parsed, validation,
        decisions={"Xylophone Studies": Decision(raw_value="Xylophone Studies", accepted=False)},
        term="1", academic_year="2024/2025",
    )
    assert result.ok, result.error
    # Issue raised: Xylophone Studies (BLOCK) and 1 duplicate suggestion
    assert ValidationIssue.objects.count() >= 1
    job = ImportJob.objects.first()
    assert job.validation_issues_json


@pytest.mark.django_db
def test_fuzzy_student_name_reuses_existing_student_across_uploads(tmp_path: Path):
    p1 = write_format_b(
        tmp_path / "t1.xlsx",
        subjects=("MATHEMATICS",),
        students=[{"name": "SMITH JOHN", "scores": {"MATHEMATICS": {"ca": 20, "ex": 50}}}],
    )
    parsed1 = parse(p1)
    validation1 = run(parsed1, catalog_names=["Mathematics"])
    result1 = bulk_import(
        parsed1, validation1, decisions={},
        term="3", academic_year="2024/2025",
        imported_by="tester", source_filename="t1.xlsx",
    )
    assert result1.ok, result1.error

    p2 = write_format_b(
        tmp_path / "t2.xlsx",
        subjects=("MATHEMATICS",),
        students=[{"name": "SMITH JON", "scores": {"MATHEMATICS": {"ca": 22, "ex": 55}}}],
    )
    parsed2 = parse(p2)
    validation2 = run(parsed2, catalog_names=["Mathematics"])
    result2 = bulk_import(
        parsed2, validation2, decisions={},
        term="2", academic_year="2024/2025",
        imported_by="tester", source_filename="t2.xlsx",
    )
    assert result2.ok, result2.error

    assert Student.objects.count() == 1
    assert SubjectScore.objects.count() == 2
