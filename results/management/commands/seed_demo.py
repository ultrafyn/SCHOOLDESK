"""
Seed default lookups for a fresh SchoolDesk database.

Populates:
    * School singleton (placeholder profile)
    * 12 default Subjects (Nigerian primary curriculum)
    * 8 default GradeBands (A+, A, B+, B, C+, C, D, F)
    * 12 default RemarkTemplates (6 Form Master + 6 Principal)

Idempotent: re-running the command is safe; existing rows are left in place.
"""
from django.core.management.base import BaseCommand

from results.models import (
    GradeBand,
    RemarkTemplate,
    School,
    Subject,
    SubjectOrder,
)


DEFAULT_SUBJECTS = [
    # Aligned with results/migrations/0002_seed_initial_data.py
    ("English Language", "ENG", "core"),
    ("Mathematics", "MTH", "core"),
    ("Basic Science and Technology", "BST", "core"),
    ("Basic Digital Literacy", "BDL", "core"),
    ("Cultural and Creative Arts", "CCA", "core"),
    ("Physical Education", "PHE", "core"),
    ("Christian Religious Studies", "CRS", "core"),
    ("History", "HIS", "core"),
    ("Prevocational Studies", "PVS", "core"),
    ("Information and Communication Technology", "ICT", "core"),
    ("Social Citizenship", "SOC", "core"),
    ("Number Concept", "NOC", "core"),
    ("Language Art", "LAR", "core"),
    ("Pre-science", "PSC", "core"),
    ("Handwriting", "HDW", "core"),
    ("Songs/Rhymes", "SOR", "core"),
    ("Social Skills", "SSL", "core"),
]


# Aligned with results/migrations/0002_seed_initial_data.py
# 6 bands: A (best, position 1) down to F (worst, position 6)
DEFAULT_GRADE_BANDS = [
    ("A", 70, 100, "EXCELLENT", 1),
    ("B", 60, 69, "V.GOOD", 2),
    ("C", 50, 59, "GOOD", 3),
    ("D", 45, 49, "PASS", 4),
    ("E", 40, 44, "WEAK PASS", 5),
    ("F",  0, 39, "FAIL",  6),
]


# 6 bands per role, descending from "excellent" to "needs support".
DEFAULT_REMARKS_FM = [
    (75, 100, "Outstanding performance — keep it up."),
    (65, 74,  "Very good result — well done."),
    (55, 64,  "Commendable effort — keep working."),
    (45, 54,  "Fair attempt — push harder next term."),
    (40, 44,  "Below average — needs more practice."),
    (0,  39,  "Serious improvement needed. See form master."),
]

DEFAULT_REMARKS_PRINCIPAL = [
    (75, 100, "An excellent result. The school is proud of you."),
    (65, 74,  "A very good performance — congratulations."),
    (55, 64,  "A good result. Aim higher next term."),
    (45, 54,  "You can do better. Stay focused."),
    (40, 44,  "Work harder; we believe in you."),
    (0,  39,  "Report to the principal with your parent / guardian."),
]


class Command(BaseCommand):
    help = "Populate default Subjects, GradeBands, RemarkTemplates, and the AUGMAT school profile."

    def handle(self, *args, **options):
        # ---- School singleton ----
        school, created = School.objects.get_or_create(pk=1)
        if created:
            school.motto = "Knowledge and Discipline"
            school.address = "Makurdi, Benue State"
            school.lga = "Makurdi"
            school.term = "1"
            school.academic_year = "2024/2025"
        school.save()
        self.stdout.write(self.style.SUCCESS(f"School: {school.school_name}"))

        # ---- Subjects ----
        for order, (name, code, section) in enumerate(DEFAULT_SUBJECTS):
            subj, created = Subject.objects.get_or_create(
                name=name, defaults={"code": code, "section": section}
            )
            SubjectOrder.objects.get_or_create(
                subject=subj,
                defaults={"display_order": order, "is_active": True, "section_group": section},
            )
        self.stdout.write(self.style.SUCCESS(f"Subjects: {Subject.objects.count()}"))

        # ---- Grade bands (replace all to keep thresholds consistent) ----
        if GradeBand.objects.count() == 0:
            for letter, lo, hi, remark, pos in DEFAULT_GRADE_BANDS:
                GradeBand.objects.create(
                    letter=letter, min_score=lo, max_score=hi, remark=remark, position_in_ranking=pos
                )
            self.stdout.write(self.style.SUCCESS(f"GradeBands: {GradeBand.objects.count()}"))

        # ---- Remark templates ----
        if RemarkTemplate.objects.count() == 0:
            for lo, hi, text in DEFAULT_REMARKS_FM:
                RemarkTemplate.objects.create(role="form_master", min_average=lo, max_average=hi, remark_text=text)
            for lo, hi, text in DEFAULT_REMARKS_PRINCIPAL:
                RemarkTemplate.objects.create(role="principal", min_average=lo, max_average=hi, remark_text=text)
            self.stdout.write(self.style.SUCCESS(f"RemarkTemplates: {RemarkTemplate.objects.count()}"))

        self.stdout.write(self.style.SUCCESS("seed_demo complete."))
