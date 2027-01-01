"""Smoke tests for the configuration views (C1–C4)."""
import pytest

from results.models import GradeBand, RemarkTemplate, School, Subject, SubjectOrder


# ---------------------------------------------------------------------------
# C1 — School settings
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_school_settings_renders(client):
    resp = client.get("/settings/")
    assert resp.status_code == 200
    assert b"School Settings" in resp.content
    assert b"AUGMAT" in resp.content
    assert b'name="school_name"' not in resp.content
    assert b'name="logo"' not in resp.content
    assert b'/media/logos/augmatLogo.png' in resp.content


@pytest.mark.django_db
def test_school_settings_post_cannot_change_school_name(client):
    School.get_solo()  # ensure it exists
    resp = client.post("/settings/", {
        "school_name": "Lagos Primary",  # ignored; the name is fixed
        "motto": "Excellence",
        "address": "1 Marina Rd",
        "lga": "Lagos Island",
        "term": "2",
        "academic_year": "2025/2026",
    })
    assert resp.status_code == 302  # redirect after save
    s = School.get_solo()
    assert s.school_name == "AUGMAT"
    assert s.motto == "Excellence"
    assert s.term == "2"
    assert s.academic_year == "2025/2026"


@pytest.mark.django_db
def test_school_name_is_fixed_when_school_is_saved():
    school = School.get_solo()
    school.school_name = "Different School"
    school.logo = "logos/other-logo.png"
    school.save(update_fields={"school_name", "logo"})
    assert school.school_name == "AUGMAT"
    assert school.logo.name == "logos/augmatLogo.png"
    school.refresh_from_db()
    assert school.school_name == "AUGMAT"
    assert school.logo.name == "logos/augmatLogo.png"


@pytest.mark.django_db
def test_school_settings_ignores_invalid_term(client):
    School.get_solo()
    client.post("/settings/", {
        "school_name": "X", "motto": "", "address": "", "lga": "",
        "term": "9",  # invalid — should be ignored
        "academic_year": "2024/2025",
    })
    assert School.get_solo().term == "1"  # default unchanged


@pytest.mark.django_db
def test_school_settings_links_to_subpages(client):
    resp = client.get("/settings/")
    assert b"/settings/grade-bands/" in resp.content
    assert b"/settings/remarks/" in resp.content
    assert b"/settings/subjects/" in resp.content


# ---------------------------------------------------------------------------
# C2 — Grade bands
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_grade_band_list_renders(client):
    GradeBand.objects.create(letter="A", min_score=70, max_score=100, remark="EXCELLENT", position_in_ranking=1)
    resp = client.get("/settings/grade-bands/")
    assert resp.status_code == 200
    assert b"Grade Bands" in resp.content
    assert b">A<" in resp.content or b"A (70" in resp.content


@pytest.mark.django_db
def test_grade_band_new_creates(client):
    resp = client.post("/settings/grade-bands/new/", {
        "letter": "X",
        "min_score": 10,
        "max_score": 19,
        "remark": "OK",
        "position_in_ranking": 9,
    })
    assert resp.status_code == 302
    assert GradeBand.objects.filter(letter="X").exists()


@pytest.mark.django_db
def test_grade_band_edit_updates(client):
    band = GradeBand.objects.create(letter="A", min_score=70, max_score=100, remark="EXCELLENT", position_in_ranking=1)
    resp = client.post(f"/settings/grade-bands/{band.pk}/edit/", {
        "letter": "A",
        "min_score": 75,
        "max_score": 100,
        "remark": "BRILLIANT",
        "position_in_ranking": 1,
    })
    assert resp.status_code == 302
    band.refresh_from_db()
    assert band.min_score == 75
    assert band.remark == "BRILLIANT"


@pytest.mark.django_db
def test_grade_band_edit_rejects_invalid_range(client):
    band = GradeBand.objects.create(letter="A", min_score=70, max_score=100, remark="EXCELLENT", position_in_ranking=1)
    resp = client.post(f"/settings/grade-bands/{band.pk}/edit/", {
        "letter": "A",
        "min_score": 90,  # > max
        "max_score": 80,
        "remark": "BROKEN",
        "position_in_ranking": 1,
    })
    # Redirects back to edit form (with error message)
    assert resp.status_code == 302
    band.refresh_from_db()
    assert band.remark == "EXCELLENT"  # unchanged


@pytest.mark.django_db
def test_grade_band_delete(client):
    band = GradeBand.objects.create(letter="A", min_score=70, max_score=100, remark="EXCELLENT", position_in_ranking=1)
    resp = client.post(f"/settings/grade-bands/{band.pk}/delete/")
    assert resp.status_code == 302
    assert not GradeBand.objects.filter(pk=band.pk).exists()


# ---------------------------------------------------------------------------
# C3 — Remark templates
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_remark_list_renders(client):
    RemarkTemplate.objects.create(role="form_master", min_average=70, max_average=100, remark_text="Great!")
    resp = client.get("/settings/remarks/")
    assert resp.status_code == 200
    assert b"Remark Templates" in resp.content
    assert b"Great!" in resp.content


@pytest.mark.django_db
def test_remark_new_creates(client):
    resp = client.post("/settings/remarks/new/", {
        "role": "principal",
        "min_average": 50,
        "max_average": 59,
        "remark_text": "Keep it up.",
    })
    assert resp.status_code == 302
    assert RemarkTemplate.objects.filter(role="principal", min_average=50).exists()


@pytest.mark.django_db
def test_remark_edit_updates(client):
    r = RemarkTemplate.objects.create(role="form_master", min_average=70, max_average=100, remark_text="Old")
    resp = client.post(f"/settings/remarks/{r.pk}/edit/", {
        "role": "form_master",
        "min_average": 70,
        "max_average": 100,
        "remark_text": "New and improved",
    })
    assert resp.status_code == 302
    r.refresh_from_db()
    assert r.remark_text == "New and improved"


@pytest.mark.django_db
def test_remark_rejects_invalid_role(client):
    resp = client.post("/settings/remarks/new/", {
        "role": "headmaster",  # invalid
        "min_average": 0,
        "max_average": 100,
        "remark_text": "X",
    })
    assert resp.status_code == 302
    assert not RemarkTemplate.objects.exists()


@pytest.mark.django_db
def test_remark_delete(client):
    r = RemarkTemplate.objects.create(role="form_master", min_average=70, max_average=100, remark_text="X")
    resp = client.post(f"/settings/remarks/{r.pk}/delete/")
    assert resp.status_code == 302
    assert not RemarkTemplate.objects.filter(pk=r.pk).exists()


# ---------------------------------------------------------------------------
# C4 — Subject catalog
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_subject_list_renders(client):
    s = Subject.objects.create(name="Mathematics", code="MTH", section="core")
    SubjectOrder.objects.create(subject=s, display_order=1, is_active=True)
    resp = client.get("/settings/subjects/")
    assert resp.status_code == 200
    assert b"Mathematics" in resp.content
    assert b"Subject Catalog" in resp.content


@pytest.mark.django_db
def test_subject_new_creates_with_ordering(client):
    resp = client.post("/settings/subjects/new/", {
        "name": "NewSubject",
        "code": "NEW",
        "section": "elective",
        "display_order": "5",
        "is_active": "on",
    })
    assert resp.status_code == 302
    s = Subject.objects.get(name="NewSubject")
    assert s.section == "elective"
    assert s.ordering.display_order == 5
    assert s.ordering.is_active is True


@pytest.mark.django_db
def test_subject_edit_updates_and_keeps_ordering(client):
    s = Subject.objects.create(name="Mathematics", code="MTH", section="core")
    SubjectOrder.objects.create(subject=s, display_order=1, is_active=True)
    resp = client.post(f"/settings/subjects/{s.pk}/edit/", {
        "name": "Maths",
        "code": "MTH",
        "section": "core",
        "display_order": "2",
        "is_active": "",
    })
    assert resp.status_code == 302
    s.refresh_from_db()
    assert s.name == "Maths"
    assert s.ordering.display_order == 2
    assert s.ordering.is_active is False


@pytest.mark.django_db
def test_subject_delete_removes_subject_and_ordering(client):
    s = Subject.objects.create(name="Mathematics", code="MTH", section="core")
    SubjectOrder.objects.create(subject=s, display_order=1, is_active=True)
    resp = client.post(f"/settings/subjects/{s.pk}/delete/")
    assert resp.status_code == 302
    assert not Subject.objects.filter(pk=s.pk).exists()
    assert not SubjectOrder.objects.filter(subject=s).exists()


@pytest.mark.django_db
def test_subject_new_rejects_empty_name(client):
    resp = client.post("/settings/subjects/new/", {
        "name": "",
        "code": "X",
        "section": "core",
        "display_order": "0",
    })
    assert resp.status_code == 302
    assert not Subject.objects.exists()


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_top_nav_includes_settings_link(client):
    resp = client.get("/")
    assert b"/settings/" in resp.content


# ---------------------------------------------------------------------------
# C4 — Bulk import subjects from an Excel file
# ---------------------------------------------------------------------------
import io
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from results.tests.fixtures_builders import write_format_b
from results.views.config import SUBJECT_IMPORT_KEY


@pytest.fixture
def fmt_b_file(tmp_path):
    """Write a Format B workbook containing two subjects and return its path."""
    p = tmp_path / "import.xlsx"
    write_format_b(
        p,
        class_name="Primary Five",
        subjects=("MATHEMATICS", "ENGLISH"),
        students=(
            {"name": "Aaa Bbb", "scores": {"MATHEMATICS": {"ca": 20, "ex": 50},
                                           "ENGLISH": {"ca": 18, "ex": 45}}},
            {"name": "Ccc Ddd", "scores": {"MATHEMATICS": {"ca": 22, "ex": 60},
                                           "ENGLISH": {"ca": 25, "ex": 55}}},
        ),
    )
    return p


@pytest.mark.django_db
def test_subject_import_upload_with_file_routes_to_preview(client, fmt_b_file, tmp_path):
    with open(fmt_b_file, "rb") as fh:
        resp = client.post(
            "/settings/subjects/import/",
            data={"file": SimpleUploadedFile("import.xlsx", fh.read(),
                                              content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    assert resp.status_code == 302
    assert resp["Location"].endswith("/settings/subjects/import/preview/")
    session_state = client.session[SUBJECT_IMPORT_KEY]
    assert sorted(session_state["names"]) == ["ENGLISH", "MATHEMATICS"]
    assert session_state["source"] == "import.xlsx"


@pytest.mark.django_db
def test_subject_import_preview_lists_new_and_existing(client, fmt_b_file):
    Subject.objects.create(name="MATHEMATICS", code="MTH", section="core")
    with open(fmt_b_file, "rb") as fh:
        client.post(
            "/settings/subjects/import/",
            data={"file": SimpleUploadedFile("import.xlsx", fh.read(),
                                              content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    resp = client.get("/settings/subjects/import/preview/")
    assert resp.status_code == 200
    body = resp.content.decode()
    # ENGLISH is new and listed for import
    assert "ENGLISH" in body
    assert "MATHEMATICS" in body
    # MATHEMATICS should appear under "Already in catalog" header
    assert "Already in catalog" in body


@pytest.mark.django_db
def test_subject_import_preview_post_creates_only_checked(client, fmt_b_file):
    Subject.objects.create(name="MATHEMATICS", code="MTH", section="core")
    with open(fmt_b_file, "rb") as fh:
        client.post(
            "/settings/subjects/import/",
            data={"file": SimpleUploadedFile("import.xlsx", fh.read(),
                                              content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    # POST the preview form — only tick ENGLISH, leave MATHEMATICS untouched.
    resp = client.post("/settings/subjects/import/preview/", {
        "include_ENGLISH": "on",
        "section_ENGLISH": "core",
        "order_ENGLISH": "10",
        # MATHEMATICS intentionally not ticked (also already in catalog)
    })
    assert resp.status_code == 302
    assert Subject.objects.filter(name="ENGLISH").exists()
    # Session should be cleared after import
    assert SUBJECT_IMPORT_KEY not in client.session
    # MATHEMATICS existed already; counts are unchanged
    assert Subject.objects.filter(name="MATHEMATICS").count() == 1


@pytest.mark.django_db
def test_subject_import_skips_already_in_catalog(client, fmt_b_file):
    Subject.objects.create(name="MATHEMATICS", code="MTH", section="core")
    Subject.objects.create(name="ENGLISH", code="ENG", section="core")
    with open(fmt_b_file, "rb") as fh:
        client.post(
            "/settings/subjects/import/",
            data={"file": SimpleUploadedFile("import.xlsx", fh.read(),
                                              content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
    before = Subject.objects.count()
    resp = client.get("/settings/subjects/import/preview/")
    assert resp.status_code == 200
    # Nothing to import
    assert b"No new subjects to add" in resp.content
    assert Subject.objects.count() == before


@pytest.mark.django_db
def test_subject_import_falls_back_to_session_upload(client, fmt_b_file):
    """If no file is uploaded but the recent /upload/ session has a saved
    path, the import view uses that file."""
    # Seed an upload_state session entry pointing at the real file.
    s = client.session
    s["upload_state"] = {
        "saved_path": str(fmt_b_file),
        "filename": "from-upload.xlsx",
        "term": "1",
        "academic_year": "2024/2025",
        "validation": {"suggestions": [], "blocks": []},
        "parsed_summary": {"rows": [], "filename": "from-upload.xlsx", "errors": []},
    }
    s.save()
    # POST with no file -> should fall back to the session path.
    resp = client.post("/settings/subjects/import/", data={})
    assert resp.status_code == 302
    assert resp["Location"].endswith("/settings/subjects/import/preview/")
    state = client.session[SUBJECT_IMPORT_KEY]
    assert sorted(state["names"]) == ["ENGLISH", "MATHEMATICS"]
    assert state["source"] == "from-upload.xlsx"