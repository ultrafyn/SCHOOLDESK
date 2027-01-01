"""School-wide constants that don't belong on any single model.

These are conventions shared across views, templates, and tests. Keep
them in one place so renaming a class level is a one-line change.
"""
from __future__ import annotations

SCHOOL_NAME = "AUGMAT"
SCHOOL_LOGO = "logos/augmatLogo.png"

# Canonical class levels for AUGMAT Nursery & Primary School.
# Stored verbatim in `Student.class_name` (the DB column accepts only
# these strings once the model field's `choices=` is updated).
SCHOOL_CLASSES: list[str] = [
    "KINDERGARTEN",
    "NURSERY ONE",
    "NURSERY TWO",
    "LOWER BASIC ONE",
    "LOWER BASIC TWO",
    "LOWER BASIC THREE",
    "MIDDLE BASIC FOUR",
    "MIDDLE BASIC FIVE",
    "MIDDLE BASIC SIX",
]


def display_name(class_name: str) -> str:
    """Convert "PRIMARY FIVE" -> "Primary Five" for human-readable labels."""
    return class_name.title()


# Display strings for the UI. Forms and templates that want a friendlier
# label pull from here.
SCHOOL_CLASSES_DISPLAY: dict[str, str] = {
    c: display_name(c) for c in SCHOOL_CLASSES
}

# Fixed subject count used in the cumulative footer average.
# Total marks obtained ÷ (this × terms present): 1 term → 9, 2 → 18, 3 → 27.
CUMULATIVE_SUBJECT_COUNT = 9
