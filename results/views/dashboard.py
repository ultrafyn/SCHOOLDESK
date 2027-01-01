"""Dashboard / home view."""
from django.db import transaction
from django.db.models import Count
from django.shortcuts import render

from results.constants import SCHOOL_CLASSES, SCHOOL_CLASSES_DISPLAY
from results.models import ImportJob, School, Student, SubjectScore
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.contrib import messages


def home(request):
    school = School.get_solo()
    recent = ImportJob.objects.order_by("-imported_at")[:5]

    # Per-class counts. Single grouped query — keeps it cheap even with
    # hundreds of students.
    counts_qs = (
        Student.objects.values("class_name").annotate(count=Count("id"))
    )
    counts: dict[str, int] = {c: 0 for c in SCHOOL_CLASSES}
    for row in counts_qs:
        if row["class_name"] in counts:
            counts[row["class_name"]] = row["count"]

    return render(request, "dashboard.html", {
        "school": school,
        "recent_imports": recent,
        "school_classes": SCHOOL_CLASSES,
        "class_display": SCHOOL_CLASSES_DISPLAY,
        "class_counts": counts,
    })


@require_POST
def delete_import(request, job_id: int):
    """Delete a recorded ImportJob entry and its imported rows.

    This removes any SubjectScore rows attributed to the import and then
    deletes any students created by that import if they have no remaining
    scores. Validation issue audit rows are cascaded by the ImportJob FK.
    """
    job = get_object_or_404(ImportJob, pk=job_id)
    with transaction.atomic():
        SubjectScore.objects.filter(import_job=job).delete()
        for student in Student.objects.filter(created_by_import_job=job):
            if not student.scores.exists():
                student.delete()
        job.delete()
    messages.success(request, "Import and its imported results deleted.")
    return redirect("results:home")
