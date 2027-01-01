"""
SchoolDesk data model.

The fact table is SubjectScore. Everything else is a dimension, a rule,
or an audit artefact. See docs/spec.md §4 and docs/data-model.md.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import models

from .constants import SCHOOL_CLASSES, SCHOOL_LOGO, SCHOOL_NAME, display_name


# ---------------------------------------------------------------------------
# Section / status choices
# ---------------------------------------------------------------------------
SECTION_CHOICES = [
    ("core", "Core"),
    ("elective", "Elective"),
    ("vocational", "Vocational"),
]

TERM_CHOICES = [("1", "First"), ("2", "Second"), ("3", "Third")]

SEX_CHOICES = [("M", "Male"), ("F", "Female")]

ROLE_CHOICES = [("form_master", "Form Master"), ("principal", "Principal")]

IMPORT_STATUS_CHOICES = [
    ("success", "Success"),
    ("failed", "Failed"),
    ("partial", "Partial"),
]

DECISION_CHOICES = [
    ("auto", "Auto-corrected"),
    ("accepted", "Accepted"),
    ("rejected", "Rejected"),
    ("edited", "Edited"),
]

ISSUE_KIND_CHOICES = [
    ("subject_name", "Subject name"),
    ("duplicate_student", "Duplicate student"),
    ("range_check", "Out-of-range score"),
]

ADJUSTMENT_KIND_CHOICES = [
    ("grade", "Grade"),
    ("position", "Subject position"),
    ("form_master_remark", "Form master remark"),
    ("principal_remark", "Principal remark"),
]


# ---------------------------------------------------------------------------
# 4.1  School (singleton)
# ---------------------------------------------------------------------------
class School(models.Model):
    """The single school whose results this database holds. Singleton."""

    school_name = models.CharField(
        max_length=120, default=SCHOOL_NAME, editable=False
    )
    logo = models.ImageField(
        upload_to="logos/", default=SCHOOL_LOGO, editable=False
    )
    motto = models.CharField(max_length=200, blank=True)
    address = models.CharField(max_length=200, blank=True)
    lga = models.CharField(max_length=100, blank=True, help_text="Local Government Area")
    term = models.CharField(max_length=1, choices=TERM_CHOICES, default="1")
    academic_year = models.CharField(
        max_length=9,
        help_text="Format YYYY/YYYY, e.g. 2024/2025",
        default="2024/2025",
    )
    term_ending_date = models.DateField(null=True, blank=True)
    next_term_begins = models.DateField(null=True, blank=True)
    average_age_of_class = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True
    )
    no_of_pupils_in_class = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "School profile"

    def save(self, *args, **kwargs):
        self.school_name = SCHOOL_NAME
        self.logo = SCHOOL_LOGO
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = {
                *kwargs["update_fields"], "school_name", "logo"
            }
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return SCHOOL_NAME

    @classmethod
    def get_solo(cls) -> "School":
        """Return the (only) school row, creating an empty one if missing."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


# ---------------------------------------------------------------------------
# 4.2  Student (dimension)
# ---------------------------------------------------------------------------
class Student(models.Model):
    """A learner enrolled in the school."""

    first_name = models.CharField(max_length=60)
    last_name = models.CharField(max_length=60)
    middle_name = models.CharField(max_length=60, blank=True)
    class_name = models.CharField(
        max_length=40,
        choices=[(c, c.title()) for c in SCHOOL_CLASSES],
        help_text="One of the 9 canonical school class levels.",
    )
    admission_no = models.CharField(max_length=30, unique=True)
    date_of_birth = models.DateField(null=True, blank=True)
    sex = models.CharField(max_length=1, choices=SEX_CHOICES, blank=True)
    lga = models.CharField(max_length=100, blank=True)
    year_enrolled = models.CharField(max_length=9, blank=True)
    created_by_import_job = models.ForeignKey(
        "ImportJob",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_students",
    )

    class Meta:
        ordering = ["class_name", "last_name", "first_name"]
        indexes = [
            models.Index(fields=["class_name", "last_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.last_name} {self.first_name} ({self.class_name})"

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# 4.3  Subject (curriculum reference)
# ---------------------------------------------------------------------------
class Subject(models.Model):
    """A subject the school teaches. Name is unique; section is one of core/elective/vocational."""

    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=10, blank=True)
    section = models.CharField(max_length=10, choices=SECTION_CHOICES, default="core")

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


# ---------------------------------------------------------------------------
# 4.4  SubjectScore (the fact)
# ---------------------------------------------------------------------------
class SubjectScore(models.Model):
    """One row per (student, subject, term, academic_year). The fact table."""

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="scores")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="scores")
    term = models.CharField(max_length=1, choices=TERM_CHOICES)
    academic_year = models.CharField(max_length=9)
    classwork = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.00"))
    homework = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.00"))
    first_assessment = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.00"))
    second_assessment = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.00"))
    exam_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    import_job = models.ForeignKey(
        "ImportJob",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="scores",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "subject", "term", "academic_year"],
                name="uq_score_per_student_subject_term",
            ),
        ]
        ordering = ["student", "subject"]
        indexes = [
            models.Index(fields=["term", "academic_year"]),
        ]

    def clean(self):
        """Per-cell range checks run on full_clean(). Enforced in the validator
        and importer before save; not enforced as DB-level CHECK constraints
        because the rubric (classwork 10 + homework 10 + 1st assessment 5 +
        2nd assessment 5 = 30 + exam 70 = 100) is enforced in application
        code, not as DB CHECK constraints (avoids SQLite dialect limits)."""
        from django.core.exceptions import ValidationError
        errs = {}
        if not (0 <= self.classwork <= 10):
            errs["classwork"] = "classwork out of [0, 10]"
        if not (0 <= self.homework <= 10):
            errs["homework"] = "homework out of [0, 10]"
        if not (0 <= self.first_assessment <= 5):
            errs["first_assessment"] = "first_assessment out of [0, 5]"
        if not (0 <= self.second_assessment <= 5):
            errs["second_assessment"] = "second_assessment out of [0, 5]"
        if not (0 <= self.exam_score <= 70):
            errs["exam_score"] = "exam_score out of [0, 70]"
        if errs:
            raise ValidationError(errs)

    @property
    def total_ca(self) -> Decimal:
        return (
            (self.classwork or 0)
            + (self.homework or 0)
            + (self.first_assessment or 0)
            + (self.second_assessment or 0)
        )

    @property
    def total(self) -> Decimal:
        return self.total_ca + (self.exam_score or 0)

    def __str__(self) -> str:
        return f"{self.student} / {self.subject} = {self.total}"


# ---------------------------------------------------------------------------
# 4.5  GradeBand (grading rule)
# ---------------------------------------------------------------------------
class GradeBand(models.Model):
    """A score range mapped to a letter grade and remark."""

    letter = models.CharField(max_length=2)
    min_score = models.IntegerField()
    max_score = models.IntegerField()
    remark = models.CharField(max_length=60)
    position_in_ranking = models.IntegerField(help_text="1 is best")

    class Meta:
        ordering = ["position_in_ranking"]

    def __str__(self) -> str:
        return f"{self.letter} ({self.min_score}-{self.max_score})"


# ---------------------------------------------------------------------------
# 4.6  RemarkTemplate (form-master / principal remark)
# ---------------------------------------------------------------------------
class RemarkTemplate(models.Model):
    """A remark text chosen by the student's average within a range."""

    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    min_average = models.IntegerField()
    max_average = models.IntegerField()
    remark_text = models.TextField()

    class Meta:
        ordering = ["role", "-min_average"]

    def __str__(self) -> str:
        return f"{self.role} {self.min_average}-{self.max_average}"


# ---------------------------------------------------------------------------
# 4.7  SubjectOrder (display customisation)
# ---------------------------------------------------------------------------
class SubjectOrder(models.Model):
    """Display order and active flag for a subject on the report card."""

    subject = models.OneToOneField(Subject, on_delete=models.CASCADE, related_name="ordering")
    display_order = models.IntegerField(default=0)
    section_group = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order"]

    def __str__(self) -> str:
        return f"{self.subject.name} (order={self.display_order})"


# ---------------------------------------------------------------------------
# 4.8  ImportJob (audit)
# ---------------------------------------------------------------------------
class ImportJob(models.Model):
    """One row per uploaded Excel file. Captures the audit trail."""

    source_filename = models.CharField(max_length=255)
    imported_at = models.DateTimeField(auto_now_add=True)
    imported_by = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=IMPORT_STATUS_CHOICES, default="success")
    student_count = models.IntegerField(default=0)
    score_count = models.IntegerField(default=0)
    error_count = models.IntegerField(default=0)
    validation_issues_json = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-imported_at"]

    def __str__(self) -> str:
        return f"{self.source_filename} @ {self.imported_at:%Y-%m-%d %H:%M}"


# ---------------------------------------------------------------------------
# 4.9  ValidationIssue (audit)
# ---------------------------------------------------------------------------
class ValidationIssue(models.Model):
    """One issue raised during import, with the user's resolution."""

    import_job = models.ForeignKey(ImportJob, on_delete=models.CASCADE, related_name="issues")
    kind = models.CharField(max_length=40, choices=ISSUE_KIND_CHOICES)
    raw_value = models.TextField()
    suggested_value = models.TextField(blank=True)
    confidence = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal("0.00"))
    user_decision = models.CharField(max_length=20, choices=DECISION_CHOICES, default="auto")

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.kind}: {self.raw_value!r}"


# ---------------------------------------------------------------------------
# 4.10  ClassProfile (per-class override)
# ---------------------------------------------------------------------------
class ClassProfile(models.Model):
    """Per-class override of the global School singleton's report-card fields.

    Today this is just `average_age_of_class`. Add other fields here when
    per-class overrides for them become needed.

    `class_name` is the primary key (one row per canonical class level).
    Pre-seeded by migration `0005_classprofile`.
    """

    class_name = models.CharField(
        max_length=40,
        primary_key=True,
        choices=[(c, c.title()) for c in SCHOOL_CLASSES],
        help_text="One of the 9 canonical school class levels.",
    )
    average_age_of_class = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True,
        help_text="Override of School.average_age_of_class for this class. "
                  "Blank = fall through to global, then live DOB average.",
    )

    class Meta:
        verbose_name = "Class profile"
        verbose_name_plural = "Class profiles"
        ordering = ["class_name"]

    def __str__(self) -> str:
        return f"{display_name(self.class_name)} profile"


# ---------------------------------------------------------------------------
# 4.11  ReportCardAdjustment (per-student manual override)
# ---------------------------------------------------------------------------
class ReportCardAdjustment(models.Model):
    """A manual override of an auto-computed value on a student's report card.

    Use cases:
        * Override the auto grade letter for a specific subject.
        * Override the auto subject position (e.g. for a student who was
          absent and should not be ranked).
        * Override the form master or principal remark instead of using the
          default picked from `RemarkTemplate`.

    `subject` is NULL for adjustments that apply to the overall row (e.g.
    `form_master_remark`, `principal_remark`). Each combination of
    (student, subject-or-NULL, term, academic_year, kind) is unique.
    """

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="adjustments")
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="adjustments",
        help_text="Null for overall-row adjustments (e.g. remarks).",
    )
    term = models.CharField(max_length=1, choices=TERM_CHOICES)
    academic_year = models.CharField(max_length=9)
    kind = models.CharField(max_length=24, choices=ADJUSTMENT_KIND_CHOICES)
    value = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "subject", "term", "academic_year", "kind"],
                name="uq_adjustment_per_key",
            ),
        ]
        indexes = [
            models.Index(fields=["student", "term", "academic_year"]),
        ]
        ordering = ["student", "subject", "kind"]

    def __str__(self) -> str:
        subj_label = self.subject.name if self.subject_id else "OVERALL"
        return f"{self.student} / {subj_label} / {self.kind} = {self.value!r}"
