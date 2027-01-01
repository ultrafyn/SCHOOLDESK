# Import API (v1.0)

The bulk importer is the only path through which data lands in the database.
It is invoked from the upload-confirm view; it has no direct public URL.

## Signature

```python
from results.services.importers.bulk_importer import bulk_import, Decision

result: ImportResult = bulk_import(
    parsed: ParsedFile,
    validation: ValidationResult,
    decisions: Dict[str, Decision],
    *,
    term: str,
    academic_year: str,
    imported_by: str = "",
    source_filename: str = "",
)
```

## Inputs

| Param | Type | Required | Notes |
|---|---|---|---|
| `parsed` | `ParsedFile` | yes | The output of `parsers.parse()`. |
| `validation` | `ValidationResult` | yes | The output of `validation.orchestrator.run()`. |
| `decisions` | `dict[raw_value -> Decision]` | yes | Maps a raw subject name (or other issue raw_value) to a `Decision(accepted, chosen_value)`. AUTO fixes don't need entries here; they're applied by default. |
| `term` | `str` | yes | "1" / "2" / "3". Authoritative; overrides workbook's value. |
| `academic_year` | `str` | yes | "YYYY/YYYY". Authoritative. |
| `imported_by` | `str` | no | Free text; stored on the `ImportJob`. |
| `source_filename` | `str` | no | Defaults to `parsed.raw_filename`. |

## Outputs

```python
@dataclass
class ImportResult:
    job: Optional[ImportJob]        # None if the import failed before commit
    students_created: int
    students_updated: int
    scores_created: int
    scores_updated: int
    subjects_created: int
    issues_persisted: int
    error: str                      # "" on success; "<ExceptionClass>: <msg>" on failure

    @property
    def ok(self) -> bool:           # True iff error == "" and job is not None
```

`ok` is the canonical "did this work?" check. The view displays it as a
green banner on True or a red banner on False.

## Atomicity

The whole `bulk_import` body is wrapped in `transaction.atomic()`. If any
ORM call raises — `update_or_create`, `get_or_create`, `ValidationIssue.create`,
even the `_persist_issues` loop — Django rolls the entire transaction back.

The atomicity test:

```python
def test_atomic_failure_rolls_back(tmp_path, monkeypatch):
    # ... build 100 students ...
    # patch SubjectScore.objects.update_or_create to raise on the 50th call
    result = bulk_import(...)
    assert not result.ok
    assert Student.objects.count() == 0
    assert SubjectScore.objects.count() == 0
    assert ImportJob.objects.count() == 0
```

## Idempotency

Re-importing the same file produces no duplicate rows.

- `Student.objects.update_or_create(admission_no=..., defaults=...)` —
  the admission number is `LASTNAME-FIRSTNAME-CLASSNAME` upper-cased and
  space-stripped.
- `Subject.objects.get_or_create(name=...)` — first wins; subsequent
  imports reuse the row.
- `SubjectScore.objects.update_or_create(student, subject, term, year, ...)`
  — the unique constraint on the four-field key guarantees idempotency.
- `ImportJob` is created fresh each time, so the audit trail grows.

## Worked example

```python
from pathlib import Path
from results.services.parsers import parse, ParseError
from results.services.validation.orchestrator import run
from results.services.importers.bulk_importer import bulk_import, Decision
from results.models import Subject

# 1. Parse
try:
    parsed = parse(
        Path("samples/PRIMARY 5.xlsx"),
        term="1", academic_year="2024/2025",
    )
except ParseError as exc:
    return render_error(exc.message)

# 2. Validate
catalog = list(Subject.objects.values_list("name", flat=True))
validation = run(parsed, catalog_names=catalog)

# 3. Collect user decisions
decisions = {}
for issue in validation.suggestions + validation.blocks:
    if issue.kind == "subject_name":
        # Pretend the user clicked "Accept" on every suggestion.
        decisions[issue.raw_value] = Decision(
            raw_value=issue.raw_value,
            accepted=True,
            chosen_value=issue.suggested_value,
        )

# 4. Import
result = bulk_import(
    parsed, validation, decisions,
    term="1", academic_year="2024/2025",
    imported_by="exam_officer",
)

if not result.ok:
    return render_error(result.error)

# 5. Show success
messages.success(
    request,
    f"Imported {result.students_created} students and "
    f"{result.scores_created} scores.",
)
```

## Error handling

| Condition | What happens |
|---|---|
| `term` or `academic_year` empty | `bulk_import` raises `ValueError` inside the transaction; rolled back. Result has `error="ValueError: ..."`. |
| Subject name resolution fails (BLOCK with no decision) | Subject is **dropped** from this row (no score created). The issue is recorded in `ImportJob.validation_issues_json`. The rest of the file imports normally. |
| Database is locked (rare on SQLite) | Exception bubbles up; rolled back. |
| User decision marks subject as rejected | Subject is dropped (mapped to "SKIP"). |

## What it does NOT do

- It does **not** compute grades or report-card data. That's the reporting
  service, called by the report card view.
- It does **not** create the School singleton. `seed_demo` does that.
- It does **not** enforce uniqueness on `Student.admission_no` across
  schools (we don't have multi-tenancy). For v1.0, the exam officer's
  school is the only school.
- It does **not** send email, push notifications, or anything that
  requires the network. All output is local.
