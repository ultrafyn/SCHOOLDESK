"""Per-student and bulk report card views (J2, J3)."""
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string

from results.models import School, Student
from results.services.reporting.report_card import (
    build_all_cumulative_reports,
    build_all_reports,
    build_class_cumulative_reports,
    build_class_reports,
    build_cumulative_report,
    build_report,
)


# Token the URL uses to ask for the year-end cumulative view.
CUMULATIVE = "cumulative"


def _term_token(request, school: School) -> str:
    """Return the URL term token: '1' / '2' / '3' / 'cumulative', or the
    school's default term if the URL is silent.
    """
    return (request.GET.get("term") or school.term).strip()


def _resolve_view(student: Student, term_token: str, academic_year: str):
    """Dispatch to the per-term or cumulative builder based on the URL token."""
    if term_token == CUMULATIVE:
        return build_cumulative_report(student, academic_year=academic_year)
    return build_report(student, term=term_token, academic_year=academic_year)


def student_report(request, student_id):
    student = get_object_or_404(Student, pk=student_id)
    school = School.get_solo()
    term_token = _term_token(request, school)
    academic_year = request.GET.get("academic_year") or school.academic_year
    report = _resolve_view(student, term_token, academic_year)
    return render(request, "students/report.html", {
        "school": school,
        "report": report,
        "term_token": term_token,
    })


def student_report_pdf(request, student_id):
    """Render the same report card as a PDF using WeasyPrint.

    WeasyPrint requires GTK3 runtime libraries (libpango, libcairo) on the
    host. On Windows, install via MSYS2 or the GTK3 installer from gtk.org.
    If WeasyPrint is unavailable (ImportError), we return a 503 explaining
    how to install it — the in-browser Print button on the HTML page is
    always available as a fallback.
    """
    student = get_object_or_404(Student, pk=student_id)
    school = School.get_solo()
    term_token = _term_token(request, school)
    academic_year = request.GET.get("academic_year") or school.academic_year
    report = _resolve_view(student, term_token, academic_year)
    html = render_to_string(
        "students/report.html",
        {"school": school, "report": report, "term_token": term_token, "pdf_mode": True},
        request=request,
    )
    try:
        from weasyprint import HTML
    except ImportError:
        return HttpResponse(
            "WeasyPrint is not installed on this server. "
            "Use the 'Print this report' button on the HTML page, or "
            "install WeasyPrint (requires GTK3 runtime libraries).",
            status=503,
            content_type="text/plain",
        )
    pdf = HTML(string=html, base_url=request.build_absolute_uri()).write_pdf()
    resp = HttpResponse(pdf, content_type="application/pdf")
    label = term_token if term_token != CUMULATIVE else "cumulative"
    resp["Content-Disposition"] = (
        f'inline; filename="report_{student.id}_{label}_{academic_year.replace("/", "-")}.pdf"'
    )
    return resp


def print_all(request):
    school = School.get_solo()
    term_token = _term_token(request, school)
    academic_year = request.GET.get("academic_year") or school.academic_year
    class_filter = request.GET.get("class_name", "").strip()

    if term_token == CUMULATIVE:
        if class_filter:
            reports = build_class_cumulative_reports(class_filter, academic_year=academic_year)
        else:
            reports = build_all_cumulative_reports(academic_year=academic_year)
    else:
        if class_filter:
            reports = build_class_reports(class_filter, term=term_token, academic_year=academic_year)
        else:
            reports = build_all_reports(term=term_token, academic_year=academic_year)

    return render(request, "students/print_all.html", {
        "school": school,
        "reports": reports,
        "class_filter": class_filter,
        "term": term_token,
        "academic_year": academic_year,
    })


def student_list(request):
    school = School.get_solo()
    students = Student.objects.all().order_by("class_name", "last_name", "first_name")
    from results.constants import SCHOOL_CLASSES, SCHOOL_CLASSES_DISPLAY
    selected = request.GET.get("class", "").strip()
    if selected and selected in SCHOOL_CLASSES:
        students = students.filter(class_name=selected)
    return render(request, "students/list.html", {
        "students": students,
        "school": school,
        "class_names": SCHOOL_CLASSES,
        "class_display": SCHOOL_CLASSES_DISPLAY,
        "selected_class": selected,
    })


def student_detail(request, student_id):
    student = get_object_or_404(Student, pk=student_id)
    school = School.get_solo()
    return render(request, "students/detail.html", {
        "student": student,
        "school": school,
    })