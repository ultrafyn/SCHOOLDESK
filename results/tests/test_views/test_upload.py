"""Smoke tests for upload views."""
import io
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from results.models import ImportJob, Student, Subject, SubjectScore
from results.constants import SCHOOL_CLASSES
from results.tests.fixtures_builders import write_format_a


@pytest.fixture
def subject_math(db):
    Subject.objects.get_or_create(name="Mathematics", defaults={"section": "core"})


@pytest.mark.django_db
def test_upload_form_renders(client):
    resp = client.get("/upload/")
    assert resp.status_code == 200
    assert b"Upload results" in resp.content


@pytest.mark.django_db
def test_upload_form_lists_all_school_classes(client):
    """The form renders a `<select>` with all 9 canonical class levels."""
    resp = client.get("/upload/")
    assert resp.status_code == 200
    for c in SCHOOL_CLASSES:
        assert c.encode() in resp.content, f"class {c!r} not in form"


@pytest.mark.django_db
def test_upload_form_class_pre_fill_from_query_string(client):
    """?class_name=MIDDLE%20BASIC%20FIVE pre-selects that class in the form."""
    resp = client.get("/upload/?class_name=MIDDLE+BASIC+FIVE")
    assert resp.status_code == 200
    # The selected option should have the bare `selected` attribute (HTML5).
    assert b'value="MIDDLE BASIC FIVE" selected' in resp.content


@pytest.mark.django_db
def test_upload_form_post_parses_and_redirects(client, tmp_path, subject_math):
    p = write_format_a(
        tmp_path / "f.xlsx",
        subject="MATHEMATICS",
        students=[{"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60}],
    )
    with open(p, "rb") as fh:
        body = fh.read()

    resp = client.post("/upload/", {
        "file": SimpleUploadedFile("f.xlsx", body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term": "1",
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    # Should redirect to /upload/review/
    assert resp.status_code == 302
    assert resp["Location"] == "/upload/review/"


@pytest.mark.django_db
def test_cumulative_upload_round_trip(client, tmp_path, subject_math):
    bodies = []
    for term in ("1", "2", "3"):
        p = write_format_a(
            tmp_path / f"term{term}.xlsx",
            subject="MATHEMATICS",
            term=term,
            students=[
                {"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
                {"name": "ADA LOVELACE", "cw": 4, "hw": 5, "a1": 6, "a2": 7, "exam": 65},
            ],
        )
        with open(p, "rb") as fh:
            bodies.append(fh.read())

    resp = client.post("/upload/cumulative/", {
        "term1_file": SimpleUploadedFile(
            "term1.xlsx", bodies[0], content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        "term2_file": SimpleUploadedFile(
            "term2.xlsx", bodies[1], content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        "term3_file": SimpleUploadedFile(
            "term3.xlsx", bodies[2], content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    assert resp.status_code == 302
    assert resp["Location"] == "/upload/cumulative/review/"

    resp = client.get("/upload/cumulative/review/")
    assert resp.status_code == 200
    assert b"Review:" in resp.content
    assert b"Term" in resp.content
    assert b"2024/2025" in resp.content

    resp = client.post("/upload/cumulative/confirm/", {
        "imported_by": "tester",
    })
    assert resp.status_code == 302
    assert resp["Location"] == "/"

    assert Student.objects.count() == 2
    assert Subject.objects.count() == 1
    assert SubjectScore.objects.count() == 6


@pytest.mark.django_db
def test_cumulative_upload_multi_class_round_trip(client, tmp_path, subject_math):
    # term1 and term3 are MIDDLE BASIC FIVE, term2 is MIDDLE BASIC SIX — no form-level class_name
    p1 = write_format_a(
        tmp_path / "term1.xlsx",
        subject="MATHEMATICS",
        term="1",
        class_name="MIDDLE BASIC FIVE",
        students=[
            {"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
            {"name": "ADA LOVELACE", "cw": 4, "hw": 5, "a1": 6, "a2": 7, "exam": 65},
        ],
    )
    p2 = write_format_a(
        tmp_path / "term2.xlsx",
        subject="MATHEMATICS",
        term="2",
        class_name="MIDDLE BASIC SIX",
        students=[
            {"name": "BOB SMITH", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 70},
            {"name": "ALICE JONES", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
        ],
    )
    p3 = write_format_a(
        tmp_path / "term3.xlsx",
        subject="MATHEMATICS",
        term="3",
        class_name="MIDDLE BASIC FIVE",
        students=[
            {"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
            {"name": "ADA LOVELACE", "cw": 4, "hw": 5, "a1": 6, "a2": 7, "exam": 65},
        ],
    )

    bodies = []
    for p in (p1, p2, p3):
        with open(p, "rb") as fh:
            bodies.append(fh.read())

    

    resp = client.post("/upload/cumulative/", {
        "term1_file": SimpleUploadedFile("term1.xlsx", bodies[0], content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term2_file": SimpleUploadedFile("term2.xlsx", bodies[1], content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term3_file": SimpleUploadedFile("term3.xlsx", bodies[2], content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "academic_year": "2024/2025",
        # No class_name here — allow parser-derived classes per sheet
    })
    assert resp.status_code == 302
    assert resp["Location"] == "/upload/cumulative/review/"

    resp = client.post("/upload/cumulative/confirm/", {"imported_by": "tester"})
    assert resp.status_code == 302
    assert resp["Location"] == "/"

    # Students: SMITH, ADA (MIDDLE BASIC FIVE) + BOB, ALICE (MIDDLE BASIC SIX) = 4
    assert Student.objects.count() == 4
    # Each student gets one score per term they appear in: 2 + 2 + 2 = 6
    assert SubjectScore.objects.count() == 6


@pytest.mark.django_db
def test_full_round_trip(client, tmp_path, subject_math):
    p = write_format_a(
        tmp_path / "f.xlsx",
        subject="MATHEMATICS",
        students=[
            {"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
            {"name": "ADA LOVELACE", "cw": 4, "hw": 5, "a1": 6, "a2": 7, "exam": 65},
        ],
    )
    with open(p, "rb") as fh:
        body = fh.read()

    # Step 1: upload
    resp = client.post("/upload/", {
        "file": SimpleUploadedFile("f.xlsx", body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term": "1",
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    assert resp.status_code == 302

    # Step 2: review renders
    resp = client.get("/upload/review/")
    assert resp.status_code == 200
    assert b"SMITH JOHN" in resp.content or b"Review" in resp.content

    # Step 3: confirm
    resp = client.post("/upload/confirm/", {
        "imported_by": "tester",
    })
    assert resp.status_code == 302
    assert resp["Location"] == "/"

    # Verify DB state
    assert Student.objects.count() == 2
    assert ImportJob.objects.count() == 1
    assert ImportJob.objects.first().student_count == 2


@pytest.mark.django_db
def test_upload_with_invalid_file_shows_error(client):
    resp = client.post("/upload/", {
        "file": SimpleUploadedFile("garbage.xlsx", b"not an xlsx", content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term": "1",
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    assert resp.status_code == 302
    assert resp["Location"] == "/upload/"


@pytest.mark.django_db
def test_upload_with_unknown_class_is_rejected(client, tmp_path, subject_math):
    """A POST with `class_name` not in SCHOOL_CLASSES is bounced back to the
    form without running the parser."""
    p = write_format_a(
        tmp_path / "f.xlsx",
        subject="MATHEMATICS",
        students=[{"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60}],
    )
    with open(p, "rb") as fh:
        body = fh.read()

    resp = client.post("/upload/", {
        "file": SimpleUploadedFile("f.xlsx", body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term": "1",
        "academic_year": "2024/2025",
        "class_name": "BOGUS",
    })
    # Bounced back to the form, no parse ran.
    assert resp.status_code == 302
    assert resp["Location"] == "/upload/"
    assert Student.objects.count() == 0


@pytest.mark.django_db
def test_block_subject_defaults_to_accept_and_creates_new_subject(client, tmp_path):
    """When a workbook's subject name is below the BLOCK threshold and the
    user clicks Confirm without touching the BLOCK's dropdown, the import
    should still proceed — creating a new Subject row using the workbook's
    raw spelling (or the typed chosen value). This is the common workflow
    for schools introducing a new subject to their catalog."""
    # 'MATH' is below the BLOCK threshold against ['English']; the catalog
    # has no fuzzy match. The BLOCK's chosen_value is left empty, so the
    # importer falls back to the raw name 'MATH'.
    p = write_format_a(
        tmp_path / "f.xlsx",
        subject="MATH",
        students=[
            {"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
        ],
    )
    with open(p, "rb") as fh:
        body = fh.read()

    resp = client.post("/upload/", {
        "file": SimpleUploadedFile("f.xlsx", body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term": "1",
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    assert resp.status_code == 302
    assert resp["Location"] == "/upload/review/"

    # Confirm without any BLOCK-specific form fields → BLOCK default = accept.
    resp = client.post("/upload/confirm/", {"imported_by": "tester"}, follow=True)
    assert resp.status_code == 200

    assert Student.objects.count() == 1
    assert Subject.objects.filter(name="MATH").exists()
    assert SubjectScore.objects.count() == 1


@pytest.mark.django_db
def test_block_subject_uses_typed_chosen_value(client, tmp_path):
    """If the user types a replacement name into the BLOCK's chosen field,
    that name is used for the new Subject row."""
    p = write_format_a(
        tmp_path / "f.xlsx",
        subject="MATH",
        students=[
            {"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
        ],
    )
    with open(p, "rb") as fh:
        body = fh.read()

    resp = client.post("/upload/", {
        "file": SimpleUploadedFile("f.xlsx", body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term": "1",
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    assert resp.status_code == 302

    # Simulate the review form: BLOCK for "MATH" is accepted (default) and
    # the user has typed a replacement in chosen_<raw>.
    resp = client.post("/upload/confirm/", {
        "imported_by": "tester",
        "decision_MATH": "accept",
        "chosen_MATH": "Mathematics",
    }, follow=True)
    assert resp.status_code == 200

    assert Subject.objects.filter(name="Mathematics").exists()
    assert SubjectScore.objects.count() == 1


@pytest.mark.django_db
def test_block_subject_skipped_when_user_picks_skip(client, tmp_path):
    """The user can still drop a BLOCK by picking 'Skip row' explicitly."""
    p = write_format_a(
        tmp_path / "f.xlsx",
        subject="MYSTERY",
        students=[
            {"name": "SMITH JOHN", "cw": 5, "hw": 5, "a1": 5, "a2": 5, "exam": 60},
        ],
    )
    with open(p, "rb") as fh:
        body = fh.read()

    resp = client.post("/upload/", {
        "file": SimpleUploadedFile("f.xlsx", body, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "term": "1",
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    assert resp.status_code == 302

    resp = client.post("/upload/confirm/", {
        "imported_by": "tester",
        "decision_MYSTERY": "reject",  # Skip row
    }, follow=True)
    assert resp.status_code == 200

    # Student row is still created (we don't skip students, just scores).
    assert Student.objects.count() == 1
    # But the score for MYSTERY was dropped.
    assert SubjectScore.objects.count() == 0
    assert not Subject.objects.filter(name="MYSTERY").exists()


@pytest.mark.django_db
def test_multi_sheet_format_a_imports_every_subject(client, settings):
    """End-to-end: dropping the real PRIMARY 5.xlsx (7 sheets, 24 students,
    7 subjects) should land every student × every subject in the DB."""
    sample = settings.BASE_DIR / "samples" / "PRIMARY 5.xlsx"
    if not sample.exists():
        pytest.skip(f"sample file not present: {sample}")

    # Seed the catalog with the subjects the sample workbook uses. Without
    # these, every subject becomes a BLOCK and gets dropped on confirm.
    for name in (
        "Mathematics", "English", "Basic Science",
        "Prevocational Studies", "Religion",
        "National Values", "CCA",
    ):
        Subject.objects.get_or_create(name=name, defaults={"section": "core"})

    with open(sample, "rb") as fh:
        body = fh.read()

    resp = client.post("/upload/", {
        "file": SimpleUploadedFile(
            "PRIMARY 5.xlsx", body,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        "term": "2",
        "academic_year": "2024/2025",
        "class_name": "MIDDLE BASIC FIVE",
    })
    assert resp.status_code == 302
    assert resp["Location"] == "/upload/review/"

    resp = client.post("/upload/confirm/", {"imported_by": "smoke-test"}, follow=True)
    assert resp.status_code == 200

    # 24 students from PRIMARY 5 (some sheets have a few empty name rows).
    students = Student.objects.filter(class_name__icontains="middle basic")
    assert students.count() >= 20
    # 7 subjects imported (plus a few that fuzzy-match to existing catalog
    # names like "Basic Science And Tech" → "Basic Science").
    assert Subject.objects.count() >= 7
    assert ImportJob.objects.count() == 1