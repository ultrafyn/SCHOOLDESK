"""Seed migration: ship default GradeBand + Subject + RemarkTemplate rows so a
fresh `migrate` produces a usable school on first run.

Locks the v1.1 defaults:
  - A-E grade bands (A=EXCELLENT 70+, B=VERY GOOD 60-69, C=GOOD 50-59,
    D=PASS 40-49, E=POOR 0-39) — matches the AUGMAT report card legend.
  - Standard primary subjects (Mathematics, English, …)
  - Sensible form-master & principal remarks tied to average bands

Seeding is skipped for the test runner (pytest-django) so that tests can
build their own isolated fixtures without colliding with the canonical data.
"""
import sys

from django.db import migrations


def _is_test_run() -> bool:
    """True if Django is being driven by the test runner."""
    return "test" in sys.argv or any("pytest" in a for a in sys.argv)


# Canonical defaults — see docs/spec.md §8 (DC-10, DC-11) and data-model.md.
GRADE_BANDS = [
    # (letter, min_score, max_score, remark, position_in_ranking)
    ("A", 70, 100, "EXCELLENT", 1),
    ("B", 60, 69, "V.GOOD", 2),
    ("C", 50, 59, "GOOD", 3),
    ("D", 40, 49, "PASS", 4),
    ("E", 0, 39, "POOR", 5),
]

SUBJECTS = [
    # (name, code, section, display_order, is_active)
    ("English Language", "ENG", "core", 1, True),
    ("Mathematics", "MTH", "core", 2, True),
    ("Basic Science and Technology", "BST", "core", 3, True),
    ("Basic Digital Literacy", "BDL", "core", 4, True),
    ("Cultural and Creative Arts", "CCA", "core", 5, True),
    ("Physical Education", "PHE", "core", 6, True),
    ("Christian Religious Studies", "CRS", "core", 7, True),
    ("History", "HIS", "core", 8, True),
    ("Prevocational Studies", "PVS", "core", 9, True),
    ("Information and Communication Technology", "ICT", "core", 10, True),
    ("Social Citizenship", "SOC", "core", 11, True),
    ("Number Concept", "NOC", "core", 12, True),
    ("Language Art", "LAR", "core", 13, True),
    ("Pre-science", "PSC", "core", 14, True),
    ("Handwriting", "HDW", "core", 15, True),
    ("Songs/Rhymes", "SOR", "core", 16, True),
    ("Social Skills", "SSL", "core", 17, True),
]

REMARK_TEMPLATES = [
    # (role, min_average, max_average, remark_text)
    ("form_master", 75, 100, "Outstanding result — keep it up!"),
    ("form_master", 65, 74, "Very good result — well done."),
    ("form_master", 55, 64, "Good result — aim higher next term."),
    ("form_master", 45, 54, "Fair result — work harder."),
    ("form_master", 0, 44, "Below average — please put in more effort."),
    ("principal", 75, 100, "A brilliant performance — congratulations."),
    ("principal", 65, 74, "A very good performance — congratulations."),
    ("principal", 55, 64, "A good performance — keep pushing."),
    ("principal", 45, 54, "A fair performance — there's room to grow."),
    ("principal", 0, 44, "Please pay closer attention to your studies."),
]


def _is_test_run() -> bool:
    """True if Django is being driven by the test runner (pytest-django)."""
    return "test" in sys.argv or any("pytest" in a for a in sys.argv)


def seed(apps, schema_editor):
    # Skip seeding against the test database — tests build their own fixtures.
    if _is_test_run():
        return

    GradeBand = apps.get_model("results", "GradeBand")
    Subject = apps.get_model("results", "Subject")
    SubjectOrder = apps.get_model("results", "SubjectOrder")
    RemarkTemplate = apps.get_model("results", "RemarkTemplate")

    for letter, lo, hi, remark, pos in GRADE_BANDS:
        GradeBand.objects.update_or_create(
            letter=letter,
            defaults={
                "min_score": lo,
                "max_score": hi,
                "remark": remark,
                "position_in_ranking": pos,
            },
        )

    for name, code, section, order, is_active in SUBJECTS:
        subj, _ = Subject.objects.update_or_create(
            name=name,
            defaults={"code": code, "section": section},
        )
        SubjectOrder.objects.update_or_create(
            subject=subj,
            defaults={"display_order": order, "is_active": is_active},
        )

    for role, lo, hi, text in REMARK_TEMPLATES:
        RemarkTemplate.objects.update_or_create(
            role=role, min_average=lo,
            defaults={"max_average": hi, "remark_text": text},
        )


def unseed(apps, schema_editor):
    """Reverse: delete exactly the rows we seeded. Other rows (e.g. user-created) are kept."""
    GradeBand = apps.get_model("results", "GradeBand")
    Subject = apps.get_model("results", "Subject")
    RemarkTemplate = apps.get_model("results", "RemarkTemplate")

    GradeBand.objects.filter(letter__in=[b[0] for b in GRADE_BANDS]).delete()
    Subject.objects.filter(name__in=[s[0] for s in SUBJECTS]).delete()
    RemarkTemplate.objects.filter(
        role__in=[r[0] for r in REMARK_TEMPLATES],
        min_average__in=[r[1] for r in REMARK_TEMPLATES],
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("results", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
