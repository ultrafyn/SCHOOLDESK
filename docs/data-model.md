# Data Model Reference

> The schema is **fact-led**. `SubjectScore` is the central fact; everything
> else describes a dimension, a rule, or an audit artefact.

## ERD (text)

```
                ┌───────────────────┐
                │ School (singleton)│
                └───────────────────┘

                ┌──────────────┐         ┌──────────────┐
                │   Student     │  1───n  │ SubjectScore │ n───1  Subject
                └──────────────┘         └──────────────┘
                                              │ term
                                              │ academic_year
                                              ▼
                                       (no arrow back;
                                        fact is keyed by all four above)

                ┌──────────────┐         ┌──────────────┐
                │  GradeBand    │         │  Remark      │ (role = form_master | principal)
                └──────────────┘         └──────────────┘

                ┌──────────────┐1──────1┌──────────────┐
                │   Subject     │───────│ SubjectOrder │
                └──────────────┘        └──────────────┘

                ┌──────────────┐1──────n┌──────────────┐
                │  ImportJob    │───────│ Validation   │
                └──────────────┘        └──────────────┘

                ┌──────────────┐         ┌─────────────────────┐
                │   Student    │  1───n  │ ReportCardAdjustment│ n───1  Subject (nullable)
                └──────────────┘         └─────────────────────┘
```

## Models, one paragraph each

### `School` — singleton

The single school whose results the database holds. `School.get_solo()` is a
classmethod that returns row id=1, creating it on first call. Holds the
fixed school name (`AUGMAT`) and logo (`media/logos/augmatLogo.png`), plus
motto, address, term, academic year, and four report-card header fields
(`term_ending_date`, `next_term_begins`,
`average_age_of_class`, `no_of_pupils_in_class`). **Lifecycle:** created on
`seed_demo`; the name and logo cannot be edited, while the other settings
are managed via C1 (School Settings).

### `Student` — dimension

A learner enrolled in the school. Identified by a unique `admission_no`.
Demographics are minimal by design (the school doesn't record addresses in
the spreadsheet). `class_name` is constrained to the 9 canonical class
levels defined in `results.constants.SCHOOL_CLASSES`
(`KINDERGARTEN`, `NURSERY ONE`, `NURSERY TWO`, `PRIMARY ONE`–`PRIMARY SIX`),
stored uppercase verbatim (e.g. `PRIMARY FIVE`). The home page and upload
form use this list as the single source of truth. **Lifecycle:** created
on first import; never deleted (v1.0 has no delete UI).

### `ClassProfile` — per-class override

A row per canonical class level (PK is `class_name`). Pre-seeded by
migration `0005_classprofile`. Today it carries one field —
`average_age_of_class` — that overrides `School.average_age_of_class`
when set. The report-card render chain precedence is:
`ClassProfile` → `School` → live DOB-derived average. Edited via the
class settings page (C1b); inline-editable in admin too.

### `Subject` — curriculum reference

A subject the school teaches. `name` is unique. `code` is a short code (e.g.
`MTH`). `section` is `core`, `elective`, or `vocational` — used for grouping
on the report card. **Lifecycle:** seeded by `seed_demo`; added or
re-categorised via C4 (Subject Catalog). Adding a subject mid-import is
supported by the validation pipeline.

### `SubjectScore` — fact

The fact table. One row per `(student, subject, term, academic_year)`. CA is
broken into four rubric components:

| Field              | Cap | Source                |
|--------------------|-----|-----------------------|
| `classwork`        | 10  | Format A col C        |
| `homework`         | 10  | Format A col D        |
| `first_assessment` | 5   | Format A col E        |
| `second_assessment`| 5   | Format A col F        |
| `exam_score`       | 70  | Format A col H (or Format B's EX) |

CA total (`classwork + homework + first_assessment + second_assessment`)
spans 0–30; `total = ca + exam` spans 0–100. The mid-term drills obtainable
is always 30; exam obtainable is always 70.

Format A's workbook stores narrower per-cell caps (5/5/10/10) than the model
caps (10/10/5/5) — the model is intentionally tolerant. Format B stores a
single 0–30 CA which the parser splits proportionally across the four
rubric components.

A unique constraint on the four-field key means re-importing the same file
is idempotent. **Lifecycle:** created/updated by the import pipeline; never
modified after print.

### `GradeBand` — rule

A score range mapped to a letter grade and short remark. Default 5 bands
(A → E). `position_in_ranking` orders them best-first and is used by the
report card. **Lifecycle:** seeded by `seed_demo`; edited via C2 (Grade
Bands).

### `RemarkTemplate` — rule

A free-text remark for either `form_master` or `principal` based on the
student's average within `[min_average, max_average]`. Default 6 bands per
role. **Lifecycle:** seeded by `seed_demo`; edited via C3 (Remark Templates).

### `SubjectOrder` — customisation

Display order, section override, and on/off flag for a subject. One-to-one
with `Subject`. Used by the report card view to render in a specific order.
**Lifecycle:** seeded by `seed_demo`; edited via C4 alongside `Subject`.

### `ReportCardAdjustment` — manual override

A manual override of an auto-computed value on a student's report card.
Use cases:

- Override the auto grade letter for a specific subject.
- Override the auto subject position (e.g. for a student who was absent).
- Override the form master or principal remark.

`subject` is NULL for adjustments that apply to the overall row (e.g.
`form_master_remark`, `principal_remark`). Each combination of (student,
subject-or-NULL, term, academic_year, kind) is unique. Adjustments are
scoped to per-term views only; the cumulative year-end view
(`?term=cumulative`) synthesises averaged rows in memory and does NOT
apply these overrides. **Lifecycle:**
created/edited/deleted via the per-student Adjustments screen.

### `ImportJob` — audit

One row per uploaded Excel file. Captures filename, timestamp, status,
counts, and a JSON snapshot of all raised issues. **Lifecycle:** created by
the importer; immutable thereafter.

### `ValidationIssue` — audit

One row per issue raised during the import of a file. Records kind
(subject name / duplicate / range), raw value, suggested value, confidence,
and the user's decision (`auto` if no human acted on it). **Lifecycle:**
created in the same transaction as the import it relates to; immutable.

---

## Constraints, in one place

- `Student.admission_no` UNIQUE.
- `Subject.name` UNIQUE.
- `SubjectScore(student, subject, term, academic_year)` UNIQUE.
- `SubjectScore.classwork` ∈ `[0, 10]` (model-level `clean()`).
- `SubjectScore.homework` ∈ `[0, 10]` (model-level `clean()`).
- `SubjectScore.first_assessment` ∈ `[0, 5]` (model-level `clean()`).
- `SubjectScore.second_assessment` ∈ `[0, 5]` (model-level `clean()`).
- `SubjectScore.exam_score` ∈ `[0, 70]` (model-level `clean()`).
- `ReportCardAdjustment(student, subject, term, academic_year, kind)` UNIQUE.
- `SubjectOrder.subject` 1-to-1 with `Subject` (Django-enforced).

No triggers, no stored procedures, no raw SQL.