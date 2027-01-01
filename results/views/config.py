"""Configuration pages C1–C4 (Phase 7).

These are simple CRUD over the rule tables. No fancy editor — vanilla forms
matching the existing project style. All pages are reachable from the
"Settings" sub-nav that the configuration landing page renders.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from results.constants import SCHOOL_CLASSES
from results.models import (
    ClassProfile,
    GradeBand,
    RemarkTemplate,
    School,
    Subject,
    SubjectOrder,
)
from results.services.parsers import ParseError, parse

# Key under which we stash parsed-subject candidates between the two
# subject-import views. Lives in request.session like upload_state.
SUBJECT_IMPORT_KEY = "subject_import"


# C1 --------------------------------------------------------------------------
def school_settings(request):
    """Edit the singleton School row."""
    school = School.get_solo()
    if request.method == "POST":
        school.motto = request.POST.get("motto", "").strip()
        school.address = request.POST.get("address", "").strip()
        school.lga = request.POST.get("lga", "").strip()
        term = request.POST.get("term", "").strip()
        if term in ("1", "2", "3"):
            school.term = term
        year = request.POST.get("academic_year", "").strip()
        if year:
            school.academic_year = year

        # New header-meta fields (all optional, blank-able).
        from datetime import date
        term_ending = request.POST.get("term_ending_date", "").strip()
        next_term = request.POST.get("next_term_begins", "").strip()
        school.term_ending_date = date.fromisoformat(term_ending) if term_ending else None
        school.next_term_begins = date.fromisoformat(next_term) if next_term else None

        avg_age = request.POST.get("average_age_of_class", "").strip()
        school.average_age_of_class = float(avg_age) if avg_age else None

        pupils = request.POST.get("no_of_pupils_in_class", "").strip()
        school.no_of_pupils_in_class = int(pupils) if pupils else None

        school.save()
        messages.success(request, "School settings saved.")
        return redirect("results:school_settings")
    return render(request, "config/school_settings.html", {"school": school})


# C1b ------------------------------------------------------------------------
@require_http_methods(["GET", "POST"])
def class_settings(request):
    """Per-class overrides for report-card header fields. Single form,
    one row per canonical class level. Today's only field is
    `average_age_of_class`.
    """
    profiles: dict[str, ClassProfile] = {
        p.class_name: p for p in ClassProfile.objects.all()
    }
    # Ensure every canonical class has a row (pre-seeded by 0005; defensive).
    for c in SCHOOL_CLASSES:
        profiles.setdefault(c, ClassProfile(class_name=c))

    if request.method == "POST":
        errors: list[str] = []
        with transaction.atomic():
            for c in SCHOOL_CLASSES:
                raw = request.POST.get(f"avg_{c}", "").strip()
                value: Decimal | None
                if not raw:
                    value = None
                else:
                    try:
                        value = Decimal(raw)
                    except InvalidOperation:
                        errors.append(f"{c}: '{raw}' is not a number.")
                        continue
                    if not (Decimal("0") <= value <= Decimal("40")):
                        errors.append(f"{c}: average age must be between 0 and 40.")
                        continue
                ClassProfile.objects.update_or_create(
                    class_name=c,
                    defaults={"average_age_of_class": value},
                )
        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            messages.success(request, "Class settings saved.")
        return redirect("results:class_settings")

    return render(request, "config/class_settings.html", {
        "classes": SCHOOL_CLASSES,
        "profiles": profiles,
    })


# C2 --------------------------------------------------------------------------
def grade_band_list(request):
    bands = GradeBand.objects.all()
    return render(request, "config/grade_band_list.html", {"bands": bands})


def grade_band_edit(request, band_id=None):
    band = get_object_or_404(GradeBand, pk=band_id) if band_id else None
    if request.method == "POST":
        letter = request.POST.get("letter", "").strip()
        try:
            lo = int(request.POST.get("min_score", 0))
            hi = int(request.POST.get("max_score", 0))
            pos = int(request.POST.get("position_in_ranking", 1))
        except ValueError:
            messages.error(request, "min_score, max_score and position must be integers.")
            return redirect(request.path)
        remark = request.POST.get("remark", "").strip()
        if not letter or not remark:
            messages.error(request, "Letter and remark are required.")
            return redirect(request.path)
        if not (0 <= lo <= hi <= 100):
            messages.error(request, "min/max must satisfy 0 ≤ min ≤ max ≤ 100.")
            return redirect(request.path)
        if band:
            band.letter = letter
            band.min_score = lo
            band.max_score = hi
            band.remark = remark
            band.position_in_ranking = pos
            band.save()
            messages.success(request, f"Updated grade band {letter}.")
        else:
            GradeBand.objects.create(
                letter=letter, min_score=lo, max_score=hi,
                remark=remark, position_in_ranking=pos,
            )
            messages.success(request, f"Added grade band {letter}.")
        return redirect("results:grade_band_list")
    return render(request, "config/grade_band_edit.html", {"band": band})


def grade_band_delete(request, band_id):
    get_object_or_404(GradeBand, pk=band_id).delete()
    messages.success(request, "Grade band deleted.")
    return redirect("results:grade_band_list")


# C3 --------------------------------------------------------------------------
def remark_list(request):
    rows = RemarkTemplate.objects.all().order_by("role", "-min_average")
    return render(request, "config/remark_list.html", {"rows": rows})


def remark_edit(request, remark_id=None):
    row = get_object_or_404(RemarkTemplate, pk=remark_id) if remark_id else None
    if request.method == "POST":
        role = request.POST.get("role", "")
        if role not in ("form_master", "principal"):
            messages.error(request, "Role must be form_master or principal.")
            return redirect(request.path)
        try:
            lo = int(request.POST.get("min_average", 0))
            hi = int(request.POST.get("max_average", 0))
        except ValueError:
            messages.error(request, "min_average and max_average must be integers.")
            return redirect(request.path)
        text = request.POST.get("remark_text", "").strip()
        if not text:
            messages.error(request, "Remark text is required.")
            return redirect(request.path)
        if not (0 <= lo <= hi <= 100):
            messages.error(request, "min/max must satisfy 0 ≤ min ≤ max ≤ 100.")
            return redirect(request.path)
        if row:
            row.role = role
            row.min_average = lo
            row.max_average = hi
            row.remark_text = text
            row.save()
            messages.success(request, "Remark updated.")
        else:
            RemarkTemplate.objects.create(
                role=role, min_average=lo, max_average=hi, remark_text=text,
            )
            messages.success(request, "Remark added.")
        return redirect("results:remark_list")
    return render(request, "config/remark_edit.html", {"row": row})


def remark_delete(request, remark_id):
    get_object_or_404(RemarkTemplate, pk=remark_id).delete()
    messages.success(request, "Remark deleted.")
    return redirect("results:remark_list")


# C4 --------------------------------------------------------------------------
def subject_list(request):
    subjects = Subject.objects.all().select_related("ordering")
    return render(request, "config/subject_list.html", {"subjects": subjects})


def subject_edit(request, subject_id=None):
    subject = get_object_or_404(Subject, pk=subject_id) if subject_id else None
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        code = request.POST.get("code", "").strip()
        section = request.POST.get("section", "core")
        if section not in ("core", "elective", "vocational"):
            section = "core"
        try:
            order = int(request.POST.get("display_order", 0))
        except ValueError:
            order = 0
        is_active = bool(request.POST.get("is_active"))
        if not name:
            messages.error(request, "Subject name is required.")
            return redirect(request.path)
        if subject:
            subject.name = name
            subject.code = code
            subject.section = section
            subject.save()
        else:
            subject, _ = Subject.objects.update_or_create(
                name=name, defaults={"code": code, "section": section},
            )
        SubjectOrder.objects.update_or_create(
            subject=subject,
            defaults={"display_order": order, "is_active": is_active},
        )
        messages.success(request, f"Saved subject {name}.")
        return redirect("results:subject_list")
    return render(request, "config/subject_edit.html", {"subject": subject})


def subject_delete(request, subject_id):
    get_object_or_404(Subject, pk=subject_id).delete()
    messages.success(request, "Subject deleted.")
    return redirect("results:subject_list")


# C4 — Bulk import subjects from an Excel file -------------------------------
@require_POST
def subject_import_upload(request):
    """Accept either a fresh .xlsx upload OR fall back to the most-recent
    /upload/ session's saved_path, then parse it and stash discovered subject
    names in session before redirecting to the preview page.
    """
    f = request.FILES.get("file")
    saved_path: Path | None = None
    source_label = ""

    if f:
        # Save the upload to the same MEDIA_ROOT/uploads/ the upload view uses.
        from django.conf import settings  # local import to avoid loading on module import
        import uuid

        upload_dir = Path(settings.MEDIA_ROOT) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = f"{uuid.uuid4().hex}-{Path(f.name).name}"
        saved_path = upload_dir / safe_name
        with open(saved_path, "wb") as fh:
            for chunk in f.chunks():
                fh.write(chunk)
        source_label = f.name
    else:
        # Fall back to the last file uploaded via /upload/.
        state = request.session.get("upload_state")
        if state:
            candidate = Path(state.get("saved_path", ""))
            if candidate.exists():
                saved_path = candidate
                source_label = state.get("filename", str(saved_path.name))

    if not saved_path:
        messages.error(
            request,
            "No file provided and no recently-uploaded file is available. "
            "Please pick an .xlsx file.",
        )
        return redirect("results:subject_list")

    try:
        parsed = parse(saved_path)
    except ParseError as exc:
        messages.error(request, f"Could not parse file: {exc.message}")
        return redirect("results:subject_list")
    except Exception as exc:
        messages.error(
            request,
            f"Could not parse file: {type(exc).__name__}: {exc}",
        )
        return redirect("results:subject_list")

    names = _extract_subject_names(parsed)
    if not names:
        messages.warning(
            request,
            f"No subjects found in {source_label}. "
            "Make sure the file is Format A or Format B with subject headers.",
        )
        return redirect("results:subject_list")

    request.session[SUBJECT_IMPORT_KEY] = {
        "names": names,
        "source": source_label,
        "saved_path": str(saved_path),
    }
    request.session.modified = True
    return redirect("results:subject_import_preview")


@require_http_methods(["GET", "POST"])
def subject_import_preview(request):
    """Show a preview of subjects found in the file and (on POST) import the
    ones the user ticked.
    """
    state = request.session.get(SUBJECT_IMPORT_KEY)
    if not state:
        messages.info(
            request,
            "No pending import. Upload a file or use the last uploaded one.",
        )
        return redirect("results:subject_list")

    file_names: list[str] = list(state["names"])
    catalog_names = set(Subject.objects.values_list("name", flat=True))

    # De-duplicate within the file (a subject may appear in multiple sheets/rows).
    seen: set[str] = set()
    unique_names: list[str] = []
    for n in file_names:
        if n in seen:
            continue
        seen.add(n)
        unique_names.append(n)
    new_subjects = [n for n in unique_names if n not in catalog_names]
    already_in_catalog = [n for n in unique_names if n in catalog_names]
    duplicates_in_file: list[str] = []
    if len(file_names) != len(unique_names):
        counts: dict[str, int] = {}
        for n in file_names:
            counts[n] = counts.get(n, 0) + 1
        duplicates_in_file = sorted(n for n, c in counts.items() if c > 1)

    # Default display_order for new subjects = current max + 10 * index.
    max_order = (
        SubjectOrder.objects.order_by("-display_order")
        .values_list("display_order", flat=True)
        .first()
        or 0
    )

    if request.method == "POST":
        # Read which subjects the user ticked + their section + display_order.
        chosen_names: list[str] = []
        for name in new_subjects:
            if request.POST.get(f"include_{name}"):
                chosen_names.append(name)
        sections: dict[str, str] = {}
        orders: dict[str, int] = {}
        for name in chosen_names:
            sec = request.POST.get(f"section_{name}", "core")
            if sec not in ("core", "elective", "vocational"):
                sec = "core"
            sections[name] = sec
            try:
                orders[name] = int(request.POST.get(f"order_{name}", "0"))
            except ValueError:
                orders[name] = 0

        if not chosen_names:
            messages.info(request, "No subjects selected — nothing imported.")
            # Clear session so a fresh run is needed.
            del request.session[SUBJECT_IMPORT_KEY]
            request.session.modified = True
            return redirect("results:subject_list")

        with transaction.atomic():
            for name in chosen_names:
                subject, _ = Subject.objects.update_or_create(
                    name=name,
                    defaults={"code": "", "section": sections[name]},
                )
                SubjectOrder.objects.update_or_create(
                    subject=subject,
                    defaults={
                        "display_order": orders[name],
                        "is_active": True,
                    },
                )

        skipped = len(new_subjects) - len(chosen_names)
        msg = f"Imported {len(chosen_names)} subject"
        if len(chosen_names) != 1:
            msg += "s"
        msg += "."
        if skipped:
            msg += f" Skipped {skipped} unchecked."
        if already_in_catalog:
            msg += f" {len(already_in_catalog)} already in catalog were left alone."
        messages.success(request, msg)

        del request.session[SUBJECT_IMPORT_KEY]
        request.session.modified = True
        return redirect("results:subject_list")

    # GET — render the preview.
    next_order = max_order
    previews = []
    for name in new_subjects:
        previews.append({
            "name": name,
            "section": "core",
            "display_order": next_order + 10,
            "checked": True,
        })
        next_order += 10

    return render(request, "config/subject_import_preview.html", {
        "state": state,
        "new_subjects": previews,
        "already_in_catalog": already_in_catalog,
        "duplicates_in_file": duplicates_in_file,
    })


def _extract_subject_names(parsed) -> list[str]:
    """Walk a ParsedFile and return the sorted unique subject names found in
    every student row. Skips blank names.
    """
    out: set[str] = set()
    for prow in parsed.rows:
        for student in prow.students:
            for subj in student.scores.keys():
                s = str(subj).strip()
                if s:
                    out.add(s)
    return sorted(out)
