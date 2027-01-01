"""results app URL configuration."""
from django.urls import path

from results.views import adjustments, config, dashboard, students, upload


app_name = "results"

urlpatterns = [
    path("", dashboard.home, name="home"),
    # J1 — upload journey
    path("upload/", upload.upload_form, name="upload_form"),
    path("upload/review/", upload.upload_review, name="upload_review"),
    path("upload/confirm/", upload.upload_confirm, name="upload_confirm"),
    path("upload/cumulative/", upload.upload_cumulative_form, name="upload_cumulative_form"),
    path("upload/cumulative/review/", upload.upload_cumulative_review, name="upload_cumulative_review"),
    path("upload/cumulative/confirm/", upload.upload_cumulative_confirm, name="upload_cumulative_confirm"),
    path("upload/cumulative/single/", upload.upload_cumulative_single_form, name="upload_cumulative_single_form"),
    # J2, J3 — report cards
    path("students/", students.student_list, name="student_list"),
    path("students/<int:student_id>/", students.student_detail, name="student_detail"),
    path("students/<int:student_id>/report/", students.student_report, name="student_report"),
    path("students/<int:student_id>/report.pdf", students.student_report_pdf, name="student_report_pdf"),
    path("students/print-all/", students.print_all, name="print_all"),
    # Per-student manual overrides
    path("students/<int:student_id>/adjustments/", adjustments.adjustment_list, name="adjustment_list"),
    path("students/<int:student_id>/adjustments/new/", adjustments.adjustment_edit, name="adjustment_new"),
    path("students/<int:student_id>/adjustments/<int:pk>/", adjustments.adjustment_edit, name="adjustment_edit"),
    path("students/<int:student_id>/adjustments/<int:pk>/delete/", adjustments.adjustment_delete, name="adjustment_delete"),
    # C1–C4 — configuration
    path("settings/", config.school_settings, name="school_settings"),
    path("settings/classes/", config.class_settings, name="class_settings"),
    path("settings/grade-bands/", config.grade_band_list, name="grade_band_list"),
    path("settings/grade-bands/new/", config.grade_band_edit, name="grade_band_new"),
    path("settings/grade-bands/<int:band_id>/edit/", config.grade_band_edit, name="grade_band_edit"),
    path("settings/grade-bands/<int:band_id>/delete/", config.grade_band_delete, name="grade_band_delete"),
    path("settings/remarks/", config.remark_list, name="remark_list"),
    path("settings/remarks/new/", config.remark_edit, name="remark_new"),
    path("settings/remarks/<int:remark_id>/edit/", config.remark_edit, name="remark_edit"),
    path("settings/remarks/<int:remark_id>/delete/", config.remark_delete, name="remark_delete"),
    path("settings/subjects/", config.subject_list, name="subject_list"),
    path("settings/subjects/new/", config.subject_edit, name="subject_new"),
    path("settings/subjects/import/", config.subject_import_upload, name="subject_import_upload"),
    path("settings/subjects/import/preview/", config.subject_import_preview, name="subject_import_preview"),
    path("settings/subjects/<int:subject_id>/edit/", config.subject_edit, name="subject_edit"),
    path("settings/subjects/<int:subject_id>/delete/", config.subject_delete, name="subject_delete"),
    # Import job deletion (delete the recorded import entry)
    path("imports/<int:job_id>/delete/", dashboard.delete_import, name="delete_import"),
]
