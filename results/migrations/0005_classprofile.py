"""Pre-seed ClassProfile rows for the 9 canonical class levels.

Adds the `ClassProfile` table (one row per canonical class level) so
the per-class override UI and the report-card render chain have a place
to read/write `average_age_of_class`. All rows are seeded with
`average_age_of_class=NULL`, which means "fall through to the global
School value, then live DOB average".
"""
from django.db import migrations, models


def seed(apps, schema_editor):
    from results.constants import SCHOOL_CLASSES
    ClassProfile = apps.get_model("results", "ClassProfile")
    for c in SCHOOL_CLASSES:
        ClassProfile.objects.update_or_create(
            class_name=c, defaults={"average_age_of_class": None}
        )


def unseed(apps, schema_editor):
    ClassProfile = apps.get_model("results", "ClassProfile")
    ClassProfile.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("results", "0004_alter_student_class_name"),
    ]

    operations = [
        migrations.CreateModel(
            name="ClassProfile",
            fields=[
                ("class_name", models.CharField(
                    choices=[
                        ("KINDERGARTEN", "Kindergarten"),
                        ("NURSERY ONE", "Nursery One"),
                        ("NURSERY TWO", "Nursery Two"),
                        ("PRIMARY ONE", "Primary One"),
                        ("PRIMARY TWO", "Primary Two"),
                        ("PRIMARY THREE", "Primary Three"),
                        ("PRIMARY FOUR", "Primary Four"),
                        ("PRIMARY FIVE", "Primary Five"),
                        ("PRIMARY SIX", "Primary Six"),
                    ],
                    help_text="One of the 9 canonical school class levels.",
                    max_length=40,
                    primary_key=True,
                    serialize=False,
                )),
                ("average_age_of_class", models.DecimalField(
                    blank=True, decimal_places=1, max_digits=4, null=True,
                )),
            ],
            options={
                "verbose_name": "Class profile",
                "verbose_name_plural": "Class profiles",
                "ordering": ["class_name"],
            },
        ),
        migrations.RunPython(seed, unseed),
    ]