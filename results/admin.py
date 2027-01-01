"""Django admin registrations for the results app.

Kept simple — read-only heavy, with editable convenience on `School` (the
singleton) and the rule tables (`GradeBand`, `RemarkTemplate`, `SubjectOrder`).
"""
from django.contrib import admin

from results.models import (
    ClassProfile,
    GradeBand,
    ImportJob,
    RemarkTemplate,
    ReportCardAdjustment,
    School,
    Student,
    Subject,
    SubjectOrder,
    SubjectScore,
    ValidationIssue,
)


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("school_name", "term", "academic_year")
    readonly_fields = ("school_name", "logo")
    fields = (
        "school_name", "logo", "motto", "address", "lga",
        "term", "academic_year",
        "term_ending_date", "next_term_begins",
        "average_age_of_class", "no_of_pupils_in_class",
    )


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("admission_no", "last_name", "first_name", "class_name", "sex")
    list_filter = ("class_name", "sex")
    search_fields = ("first_name", "last_name", "admission_no")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "section")
    list_filter = ("section",)
    search_fields = ("name", "code")


@admin.register(SubjectScore)
class SubjectScoreAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "term", "academic_year", "total")
    list_filter = ("term", "academic_year", "subject")
    search_fields = ("student__last_name", "student__first_name", "student__admission_no")

    def total(self, obj):
        return obj.total

    total.short_description = "Total"


@admin.register(ReportCardAdjustment)
class ReportCardAdjustmentAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "term", "academic_year", "kind", "value")
    list_filter = ("term", "academic_year", "kind")
    search_fields = ("student__last_name", "student__first_name", "value")


@admin.register(GradeBand)
class GradeBandAdmin(admin.ModelAdmin):
    list_display = ("letter", "min_score", "max_score", "position_in_ranking", "remark")
    ordering = ("position_in_ranking",)


@admin.register(RemarkTemplate)
class RemarkTemplateAdmin(admin.ModelAdmin):
    list_display = ("role", "min_average", "max_average", "remark_text")
    list_filter = ("role",)


@admin.register(SubjectOrder)
class SubjectOrderAdmin(admin.ModelAdmin):
    list_display = ("subject", "display_order", "is_active", "section_group")
    list_filter = ("is_active",)


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = ("source_filename", "imported_at", "status", "student_count", "score_count", "error_count")
    list_filter = ("status",)
    readonly_fields = ("imported_at", "validation_issues_json")


@admin.register(ValidationIssue)
class ValidationIssueAdmin(admin.ModelAdmin):
    list_display = ("import_job", "kind", "raw_value", "user_decision")
    list_filter = ("kind", "user_decision")


@admin.register(ClassProfile)
class ClassProfileAdmin(admin.ModelAdmin):
    list_display = ("class_name", "average_age_of_class")
    list_editable = ("average_age_of_class",)