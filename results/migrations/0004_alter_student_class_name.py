"""Constrain `Student.class_name` to the 9 canonical school levels.

This is a metadata-only schema change (adding `choices=` to a CharField
doesn't alter the DB column type on SQLite). The RunPython step then
normalises any pre-existing rows whose `class_name` value is a typo,
variant spelling, or was carried over from the old free-text field.
"""
from django.db import migrations, models


# Mapping from any historical class_name string -> canonical SCHOOL_CLASSES value.
# Keys are lower-cased and stripped before lookup. Anything not in this
# mapping falls through to "PRIMARY FIVE" (the existing sample workbook's
# class), which is the safest default for the AUGMAT school.
_CLASS_NAME_NORMALISATION = {
    # Nursery & kindergarten
    "kindergarten": "KINDERGARTEN", "kg": "KINDERGARTEN", "kg1": "KINDERGARTEN",
    "kg 1": "KINDERGARTEN",
    "reception": "KINDERGARTEN",
    # Nursery
    "nursery": "NURSERY ONE", "nursery 1": "NURSERY ONE", "nursery one": "NURSERY ONE",
    "n1": "NURSERY ONE", "nur1": "NURSERY ONE",
    "nursery 2": "NURSERY TWO", "nursery two": "NURSERY TWO",
    "n2": "NURSERY TWO", "nur2": "NURSERY TWO",
    # Primary (Nigerian Basic curriculum aliases included)
    "primary 1": "PRIMARY ONE", "primary one": "PRIMARY ONE", "p1": "PRIMARY ONE",
    "basic 1": "PRIMARY ONE", "basic one": "PRIMARY ONE",
    "primary 2": "PRIMARY TWO", "primary two": "PRIMARY TWO", "p2": "PRIMARY TWO",
    "basic 2": "PRIMARY TWO", "basic two": "PRIMARY TWO",
    "primary 3": "PRIMARY THREE", "primary three": "PRIMARY THREE", "p3": "PRIMARY THREE",
    "basic 3": "PRIMARY THREE", "basic three": "PRIMARY THREE",
    "primary 4": "PRIMARY FOUR", "primary four": "PRIMARY FOUR", "p4": "PRIMARY FOUR",
    "basic 4": "PRIMARY FOUR", "basic four": "PRIMARY FOUR",
    "primary 5": "PRIMARY FIVE", "primary five": "PRIMARY FIVE", "p5": "PRIMARY FIVE",
    "primary v": "PRIMARY FIVE", "fifth": "PRIMARY FIVE",
    "basic 5": "PRIMARY FIVE", "basic five": "PRIMARY FIVE",
    "primary 6": "PRIMARY SIX", "primary six": "PRIMARY SIX", "p6": "PRIMARY SIX",
    "basic 6": "PRIMARY SIX", "basic six": "PRIMARY SIX",
}

CANONICAL_CLASSES = {
    "KINDERGARTEN", "NURSERY ONE", "NURSERY TWO",
    "PRIMARY ONE", "PRIMARY TWO", "PRIMARY THREE",
    "PRIMARY FOUR", "PRIMARY FIVE", "PRIMARY SIX",
}
DEFAULT_FALLBACK = "PRIMARY FIVE"


def _normalise(value: str) -> str:
    if not value:
        return DEFAULT_FALLBACK
    key = value.strip().lower()
    if key in CANONICAL_CLASSES:
        # Already canonical (mixed-case variant).
        return next(c for c in CANONICAL_CLASSES if c.lower() == key)
    return _CLASS_NAME_NORMALISATION.get(key, DEFAULT_FALLBACK)


def normalise_class_names(apps, schema_editor):
    Student = apps.get_model("results", "Student")
    for s in Student.objects.all():
        new_value = _normalise(s.class_name)
        if new_value != s.class_name:
            s.class_name = new_value
            s.save(update_fields=["class_name"])


def reverse_noop(apps, schema_editor):
    """Reverse is a no-op — we don't try to undo the canonicalisation."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("results", "0003_reportcard_refactor"),
    ]

    operations = [
        migrations.AlterField(
            model_name="student",
            name="class_name",
            field=models.CharField(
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
            ),
        ),
        migrations.RunPython(normalise_class_names, reverse_noop),
    ]
