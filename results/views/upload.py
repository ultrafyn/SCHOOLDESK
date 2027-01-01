"""J1 — Bulk import views.

Three views form a state machine:

    GET  /upload/         → form (file picker + term/year confirm)
    POST /upload/         → parse + validate; stash result in session; redirect
    GET  /upload/review/  → render preview + issue tables
    POST /upload/review/  → accept-all shortcut
    POST /upload/confirm/ → run bulk_importer; redirect with success/error

State lives in `request.session["upload"]` (a dict). Cleared on success.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.contrib import messages
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from results.models import School, Subject
from results.constants import SCHOOL_CLASSES, SCHOOL_CLASSES_DISPLAY
from django.db import transaction
from results.services.importers.bulk_importer import (
    Decision,
    bulk_import,
)
from results.services.parsers.common import ParsedFile


def _class_choices() -> list[tuple[str, str]]:
    """List of (canonical_value, display_label) for the upload form."""
    return [(c, SCHOOL_CLASSES_DISPLAY[c]) for c in SCHOOL_CLASSES]
from results.services.parsers import ParseError, parse
from results.services.validation.orchestrator import (
    build_subject_map,
    run as run_validation,
)


SESSION_KEY = "upload_state"
SESSION_KEY_CUMULATIVE = "upload_cumulative_state"


def _stash(request, state: dict) -> None:
    request.session[SESSION_KEY] = state
    request.session.modified = True


def _pop(request) -> Optional[dict]:
    state = request.session.get(SESSION_KEY)
    if state is not None:
        del request.session[SESSION_KEY]
        request.session.modified = True
    return state


def _peek(request) -> Optional[dict]:
    return request.session.get(SESSION_KEY)


def _stash_cumulative(request, state: dict) -> None:
    request.session[SESSION_KEY_CUMULATIVE] = state
    request.session.modified = True


def _pop_cumulative(request) -> Optional[dict]:
    state = request.session.get(SESSION_KEY_CUMULATIVE)
    if state is not None:
        del request.session[SESSION_KEY_CUMULATIVE]
        request.session.modified = True
    return state


def _peek_cumulative(request) -> Optional[dict]:
    return request.session.get(SESSION_KEY_CUMULATIVE)


def _combine_parsed_files(parsed_files: list[ParsedFile], filenames: list[str]) -> ParsedFile:
    combined = ParsedFile(rows=[], raw_filename=", ".join(filenames), errors=[])
    for parsed in parsed_files:
        combined.rows.extend(parsed.rows)
        combined.errors.extend(parsed.errors)
    return combined


# ---------------------------------------------------------------------------
# /upload/  — file picker
# ---------------------------------------------------------------------------
@require_http_methods(["GET", "POST"])
def upload_form(request):
    school = School.get_solo()

    if request.method == "GET":
        # Pre-fill class from `?class_name=…` (set by the home page tile)
        # or from the school singleton (last-used class).
        default_class = request.GET.get("class_name", "").strip()
        if default_class not in SCHOOL_CLASSES:
            default_class = SCHOOL_CLASSES[0]
        return render(request, "upload/form.html", {
            "school": school,
            "default_term": school.term,
            "default_year": school.academic_year,
            "default_class": default_class,
            "class_choices": _class_choices(),
        })

    # POST — file upload
    f = request.FILES.get("file")
    if not f:
        messages.error(request, "No file uploaded.")
        return redirect("results:upload_form")

    class_name = request.POST.get("class_name", "").strip()
    if class_name not in SCHOOL_CLASSES:
        messages.error(request, f"Unknown class '{class_name}'.")
        return redirect("results:upload_form")

    term = request.POST.get("term") or school.term
    academic_year = request.POST.get("academic_year") or school.academic_year

    # Save to a tmp path under MEDIA_ROOT/uploads/
    upload_dir = Path(settings.MEDIA_ROOT) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}-{Path(f.name).name}"
    saved_path = upload_dir / safe_name
    with open(saved_path, "wb") as fh:
        for chunk in f.chunks():
            fh.write(chunk)

    # Parse — Format A only (one subject per file, from the form master).
    try:
        parsed = parse(saved_path, force_format="a", term=term, academic_year=academic_year)
    except ParseError as exc:
        messages.error(request, f"Could not parse file: {exc.message}")
        return redirect("results:upload_form")
    except Exception as exc:
        messages.error(request, f"Could not parse file: {type(exc).__name__}: {exc}")
        return redirect("results:upload_form")

    # Validate
    catalog = list(Subject.objects.values_list("name", flat=True))
    validation = run_validation(parsed, catalog_names=catalog)

    # Stash
    _stash(request, {
        "saved_path": str(saved_path),
        "filename": f.name,
        "term": term,
        "academic_year": academic_year,
        "class_name": class_name,
        "imported_by": request.POST.get("imported_by", ""),
        "validation": validation.to_dict(),
        "parsed_summary": _summarise_parsed(parsed),
    })

    return redirect("results:upload_review")


# ---------------------------------------------------------------------------
# /upload/review/  — preview + issue handling for a single term file
@require_http_methods(["GET", "POST"])
def upload_review(request):
    state = _peek(request)
    if not state:
        messages.info(request, "Start by uploading a file.")
        return redirect("results:upload_form")

    if request.method == "POST":
        new_state = dict(state)
        for issue in new_state["validation"]["suggestions"]:
            issue["user_decision"] = "accepted"
        new_state["validation"]["suggestions"] = [
            i for i in new_state["validation"]["suggestions"]
            if i.get("user_decision") == "accepted"
        ]
        _stash(request, new_state)
        messages.success(request, "All suggestions accepted.")
        return redirect("results:upload_review")

    return render(request, "upload/review.html", {
        "state": state,
        "validation": state["validation"],
    })


# ---------------------------------------------------------------------------
# /upload/confirm/  — write to DB
@require_POST
def upload_confirm(request):
    state = _pop(request)
    if not state:
        messages.error(request, "Upload state expired. Please re-upload.")
        return redirect("results:upload_form")

    saved_path = Path(state["saved_path"])
    if not saved_path.exists():
        messages.error(request, "Uploaded file is missing. Please re-upload.")
        return redirect("results:upload_form")

    try:
        parsed = parse(
            saved_path, force_format="a",
            term=state["term"], academic_year=state["academic_year"],
        )
    except ParseError as exc:
        messages.error(request, f"Could not re-parse file: {exc.message}")
        return redirect("results:upload_form")
    except Exception as exc:
        messages.error(request, f"Could not re-parse file: {type(exc).__name__}: {exc}")
        return redirect("results:upload_form")

    catalog = list(Subject.objects.values_list("name", flat=True))
    validation = run_validation(parsed, catalog_names=catalog)

    decisions = {}
    for issue in validation.suggestions + validation.blocks:
        raw = issue.raw_value
        post_field = f"decision_{raw}"
        default = "accept"
        user_choice = request.POST.get(post_field, default)
        if user_choice == "accept":
            chosen = request.POST.get(f"chosen_{raw}", issue.suggested_value) or issue.suggested_value
            decisions[raw] = Decision(raw_value=raw, accepted=True, chosen_value=chosen or raw)
        elif user_choice == "reject":
            decisions[raw] = Decision(raw_value=raw, accepted=False)

    result = bulk_import(
        parsed, validation, decisions,
        term=state["term"], academic_year=state["academic_year"],
        imported_by=request.POST.get("imported_by", ""),
        source_filename=state["filename"],
        class_name=state.get("class_name", ""),
    )

    if not result.ok:
        messages.error(request, f"Import failed: {result.error}")
        return redirect("results:upload_form")

    messages.success(
        request,
        f"Imported {result.students_created} students and "
        f"{result.scores_created} scores from {state['filename']}.",
    )
    try:
        saved_path.unlink()
    except OSError:
        pass
    return redirect("results:home")


# ---------------------------------------------------------------------------
# /upload/cumulative/ — multiple files, same student set across terms
@require_http_methods(["GET", "POST"])
def upload_cumulative_form(request):
    school = School.get_solo()

    if request.method == "GET":
        default_class = request.GET.get("class_name", "").strip()
        if default_class not in SCHOOL_CLASSES:
            default_class = SCHOOL_CLASSES[0]
        return render(request, "upload/cumulative_form.html", {
            "school": school,
            "default_year": school.academic_year,
            "default_class": default_class,
            "class_choices": _class_choices(),
        })

    class_name = request.POST.get("class_name", "").strip()
    # Allow an empty class_name for multi-class imports. If supplied, validate.
    if class_name and class_name not in SCHOOL_CLASSES:
        messages.error(request, f"Unknown class '{class_name}'.")
        return redirect("results:upload_cumulative_form")

    academic_year = request.POST.get("academic_year") or school.academic_year
    files = []
    for field_name in ("term1_file", "term2_file", "term3_file"):
        f = request.FILES.get(field_name)
        if not f:
            messages.error(request, "All three term files must be uploaded.")
            return redirect("results:upload_cumulative_form")
        files.append(f)

    upload_dir = Path(settings.MEDIA_ROOT) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_paths = []
    filenames = []
    for idx, f in enumerate(files, start=1):
        safe_name = f"{uuid.uuid4().hex}-term{idx}-{Path(f.name).name}"
        saved_path = upload_dir / safe_name
        with open(saved_path, "wb") as fh:
            for chunk in f.chunks():
                fh.write(chunk)
        saved_paths.append(saved_path)
        filenames.append(f.name)

    parsed_files = []
    for idx, path in enumerate(saved_paths, start=1):
        try:
            parsed_files.append(
                parse(path, force_format="a", term=str(idx), academic_year=academic_year)
            )
        except ParseError as exc:
            messages.error(request, f"Could not parse term {idx} file: {exc.message}")
            return redirect("results:upload_cumulative_form")
        except Exception as exc:
            messages.error(request, f"Could not parse term {idx} file: {type(exc).__name__}: {exc}")
            return redirect("results:upload_cumulative_form")

    combined = _combine_parsed_files(parsed_files, filenames)
    catalog = list(Subject.objects.values_list("name", flat=True))
    validation = run_validation(combined, catalog_names=catalog)

    _stash_cumulative(request, {
        "saved_paths": [str(p) for p in saved_paths],
        "filenames": filenames,
        "filename": ", ".join(filenames),
        "academic_year": academic_year,
        "class_name": class_name,
        "imported_by": request.POST.get("imported_by", ""),
        "validation": validation.to_dict(),
        "parsed_summary": _summarise_parsed(combined),
    })
    return redirect("results:upload_cumulative_review")


# ---------------------------------------------------------------------------
# /upload/cumulative/review/  — preview + issues for 3-term upload
@require_http_methods(["GET", "POST"])
def upload_cumulative_review(request):
    state = _peek_cumulative(request)
    if not state:
        messages.info(request, "Start by uploading cumulative term files.")
        return redirect("results:upload_cumulative_form")

    if request.method == "POST":
        new_state = dict(state)
        for issue in new_state["validation"]["suggestions"]:
            issue["user_decision"] = "accepted"
        new_state["validation"]["suggestions"] = [
            i for i in new_state["validation"]["suggestions"]
            if i.get("user_decision") == "accepted"
        ]
        _stash_cumulative(request, new_state)
        messages.success(request, "All suggestions accepted.")
        return redirect("results:upload_cumulative_review")

    return render(request, "upload/review.html", {
        "state": state,
        "validation": state["validation"],
    })


# ---------------------------------------------------------------------------
# /upload/cumulative/single/  — single-file cumulative upload (Format C)
#
# The exam officer exports one workbook (`CUMMULATIVE.xlsx`) holding every
# class in separate sheets, with 1st/2nd/3rd-term totals pre-aggregated
# per subject per student. We accept the workbook, route it through
# `parsers.format_c` once per term, and write the three term slices
# into the DB so the existing ?term=cumulative view can render the
# averaged year-end report.
# ---------------------------------------------------------------------------
@require_http_methods(["GET", "POST"])
def upload_cumulative_single_form(request):
    school = School.get_solo()
    if request.method == "GET":
        return render(request, "upload/cumulative_single_form.html", {
            "school": school,
            "default_year": school.academic_year,
        })

    f = request.FILES.get("file")
    if not f:
        messages.error(request, "No file uploaded.")
        return redirect("results:upload_cumulative_single_form")

    academic_year = request.POST.get("academic_year") or school.academic_year
    uploaded_by = request.POST.get("imported_by", "")

    upload_dir = Path(settings.MEDIA_ROOT) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}-cumulative-{Path(f.name).name}"
    saved_path = upload_dir / safe_name
    with open(saved_path, "wb") as fh:
        for chunk in f.chunks():
            fh.write(chunk)

    # Parse + validate three times (once per term). We collect per-term
    # parsed files into session state so the confirm step can re-parse
    # from disk (we never trust session-stored parsed data).
    parsed_files = []
    parse_errors = []
    for term_idx in (1, 2, 3):
        try:
            parsed_files.append(
                parse(
                    saved_path, force_format="c",
                    term=str(term_idx), academic_year=academic_year,
                )
            )
        except ParseError as exc:
            parse_errors.append(f"Term {term_idx}: {exc.message}")

    if parse_errors:
        for err in parse_errors:
            messages.error(request, err)
        try:
            saved_path.unlink()
        except OSError:
            pass
        return redirect("results:upload_cumulative_single_form")

    combined = _combine_parsed_files(parsed_files, [f.name, f.name, f.name])
    catalog = list(Subject.objects.values_list("name", flat=True))
    validation = run_validation(combined, catalog_names=catalog)

    _stash_cumulative(request, {
        "saved_paths": [str(saved_path)],
        "single_file": True,
        "filenames": [f.name],
        "filename": f.name,
        "academic_year": academic_year,
        "class_name": "",
        "imported_by": uploaded_by,
        "validation": validation.to_dict(),
        "parsed_summary": _summarise_parsed(combined),
    })
    return redirect("results:upload_cumulative_review")


# ---------------------------------------------------------------------------
# /upload/cumulative/confirm/  — write three term imports into DB atomically
@require_POST
def upload_cumulative_confirm(request):
    state = _pop_cumulative(request)
    if not state:
        messages.error(request, "Upload state expired. Please re-upload.")
        return redirect("results:upload_cumulative_form")

    saved_paths = [Path(p) for p in state.get("saved_paths", [])]
    if any(not p.exists() for p in saved_paths):
        messages.error(request, "One or more uploaded files are missing. Please re-upload.")
        return redirect("results:upload_cumulative_form")

    # Single-file cumulative (Format C) sends one path that is parsed
    # three times (once per term). Multi-file cumulative (3 separate
    # Format A files) sends three paths.
    if state.get("single_file"):
        path = saved_paths[0]
        try:
            parsed_files = [
                parse(path, force_format="c", term=str(idx), academic_year=state["academic_year"])
                for idx in (1, 2, 3)
            ]
        except ParseError as exc:
            messages.error(request, f"Could not re-parse file: {exc.message}")
            return redirect("results:upload_cumulative_single_form")
        except Exception as exc:
            messages.error(request, f"Could not re-parse file: {type(exc).__name__}: {exc}")
            return redirect("results:upload_cumulative_single_form")
        filenames = state["filenames"] * 3
    else:
        try:
            parsed_files = [
                parse(path, force_format="a", term=str(idx), academic_year=state["academic_year"])
                for idx, path in enumerate(saved_paths, start=1)
            ]
        except ParseError as exc:
            messages.error(request, f"Could not re-parse files: {exc.message}")
            return redirect("results:upload_cumulative_form")
        except Exception as exc:
            messages.error(request, f"Could not re-parse files: {type(exc).__name__}: {exc}")
            return redirect("results:upload_cumulative_form")
        filenames = state["filenames"]

    combined = _combine_parsed_files(parsed_files, state["filenames"])
    catalog = list(Subject.objects.values_list("name", flat=True))
    validation = run_validation(combined, catalog_names=catalog)

    decisions = {}
    for issue in validation.suggestions + validation.blocks:
        raw = issue.raw_value
        post_field = f"decision_{raw}"
        default = "accept"
        user_choice = request.POST.get(post_field, default)
        if user_choice == "accept":
            chosen = request.POST.get(f"chosen_{raw}", issue.suggested_value) or issue.suggested_value
            decisions[raw] = Decision(raw_value=raw, accepted=True, chosen_value=chosen or raw)
        elif user_choice == "reject":
            decisions[raw] = Decision(raw_value=raw, accepted=False)

    total_students = 0
    total_scores = 0
    total_subjects = 0
    try:
        with transaction.atomic():
            for idx, parsed in enumerate(parsed_files, start=1):
                result = bulk_import(
                    parsed, validation, decisions,
                    term=str(idx), academic_year=state["academic_year"],
                    imported_by=request.POST.get("imported_by", ""),
                    source_filename=state["filenames"][idx - 1],
                    class_name=state.get("class_name", ""),
                    atomic=False,
                )
                if not result.ok:
                    raise RuntimeError(result.error)
                total_students += result.students_created + result.students_updated
                total_scores += result.scores_created + result.scores_updated
                total_subjects += result.subjects_created
    except Exception as exc:
        messages.error(request, f"Import failed: {type(exc).__name__}: {exc}")
        return redirect("results:upload_cumulative_form")

    messages.success(
        request,
        f"Imported {total_students} student rows and {total_scores} score rows from cumulative term files.",
    )
    for path in saved_paths:
        try:
            path.unlink()
        except OSError:
            pass
    return redirect("results:home")


# ---------------------------------------------------------------------------
# Common helpers

def _summarise_parsed(parsed) -> dict:
    """Compact summary of ParsedFile for the review page."""
    rows = []
    for r in parsed.rows:
        rows.append({
            "class_name": r.class_name,
            "sheet": r.sheet,
            "student_count": len(r.students),
            "subjects": sorted({
                subj for stu in r.students for subj in stu.scores.keys()
            }),
            "term": r.term,
            "academic_year": r.academic_year,
        })
    return {
        "rows": rows,
        "filename": parsed.raw_filename,
        "errors": [{"row": e.row, "column": e.column, "message": e.message} for e in parsed.errors],
    }
