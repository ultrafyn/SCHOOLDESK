# Roadmap — SchoolDesk v1.0

Numbered task list. Each task has acceptance criteria (AC) and a rough
estimate. Estimates assume one engineer, full-time, on the role.

---

## Phase 0 — Discovery & Spec (Product Lead)

| # | Task | AC |
|---|---|---|
| 0.1 | Write `docs/spec.md` | All "musts" in the brief have a paragraph. |
| 0.2 | Write `docs/excel-format.md` | Format A documented cell-by-cell. |
| 0.3 | Write `docs/roadmap.md` (this file) | ≥ 25 numbered tasks across 9 phases. |
| 0.4 | Write `docs/architecture.md` | Django app split, deps with version pins, folder layout. |
| 0.5 | 1-page summary hand-off | One page: who / what / not-what. |

---

## Phase 1 — Data Model & Migrations (Backend)

| # | Task | AC |
|---|---|---|
| 1.1 | `django-admin startproject schooldesk` | Project skeleton runs. |
| 1.2 | `python manage.py startapp results` | App registered in `INSTALLED_APPS`. |
| 1.3 | Configure `DATABASES` to local SQLite | `db.sqlite3` file created on `migrate`. |
| 1.4 | `models.py` for all 9 entities | `makemigrations` produces one migration, no warnings. |
| 1.5 | Unique constraint on `SubjectScore(student, subject, term, academic_year)` | Verifiable in migration. |
| 1.6 | `python manage.py migrate` on fresh checkout | Runs cleanly, no errors. |
| 1.7 | `python manage.py seed_demo` | Populates 8 GradeBands, 12 RemarkTemplates, 12 Subjects. |
| 1.8 | Test fixtures for factory data | `pytest` factory yields 100 students × 7 subjects. |
| 1.9 | `docs/data-model.md` with ERD | One paragraph per model. |

---

## Phase 2 — Excel Parsers (Backend)

| # | Task | AC |
|---|---|---|
| 2.1 | `parsers/format_a.py` | Reads sample (single or multi-sheet), returns uniform in-memory shape. |
| 2.2 | `parsers/detect.py` auto-detect | Routes a file to A or B based on header inspection. |
| 2.3 | Uniform error shape `(row, col, msg)` | Every bad cell flagged with a pointer. |
| 2.4 | Tolerate formulas, blanks, decimals | All three pass tests. |
| 2.5 | Reject text-in-score cells | Pointer tested. |
| 2.6 | Reject out-of-range scores | Pointer tested. |
| 2.7 | `tests/fixtures/` xlsx files | One well-formed file per format. |
| 2.8 | `pytest tests/test_parsers/` | ≥ 85% line coverage. |
| 2.9 | `docs/parser-contract.md` | Python type hints, downstream contract. |

---

## Phase 3 — Validation Pipeline (Backend)

| # | Task | AC |
|---|---|---|
| 3.1 | `validation/subject_match.py` | SequenceMatcher ≥ 0.92 auto, 0.70–0.92 suggest, <0.70 block. |
| 3.2 | `validation/duplicate_check.py` | Same-class duplicates ≥ 0.85 flagged. |
| 3.3 | `validation/range_check.py` | CA / exam / total bounds checked. |
| 3.4 | `validation/orchestrator.py` | Returns `ValidationResult` dataclass. |
| 3.5 | Idempotent suggestion order | Same input → same output across runs. |
| 3.6 | Pre-approve auto-fixes UX hook | One-click accept-all. |
| 3.7 | Fixture triggering all three issue types | Test passes. |
| 3.8 | `docs/validation-flow.md` | Diagram of orchestrator ↔ UI. |

---

## Phase 4 — Import Pipeline & Atomic Write (Backend)

| # | Task | AC |
|---|---|---|
| 4.1 | `importers/bulk_importer.py` signature | `def bulk_import(parsed, decisions) -> ImportResult`. |
| 4.2 | `transaction.atomic()` wrapper | Verified by mid-import failure test. |
| 4.3 | `bulk_create` for new rows | 100-student test < 1s on SQLite. |
| 4.4 | `update_or_create` for existing | Idempotent re-import. |
| 4.5 | `ImportJob` + `ValidationIssue` audit rows | Created in same tx. |
| 4.6 | Rollback on any exception | DB row count unchanged. |
| 4.7 | `docs/import-api.md` | Worked example. |

---

## Phase 5 — UI: Import Journey (Frontend + Backend)

| # | Task | AC |
|---|---|---|
| 5.1 | `/upload/` view with file picker | GET renders form. |
| 5.2 | Drag-drop file picker | POST works. |
| 5.3 | `/upload/review/` preview JSON | Backend returns preview. |
| 5.4 | Issues table with per-row buttons | Approve / reject / edit. |
| 5.5 | Confirm → atomic import | Success page. |
| 5.6 | Vanilla CSS only | No Tailwind, no Bootstrap. |
| 5.7 | 360px-wide responsive | Layout works on phone. |
| 5.8 | Nav item in base template | Link visible. |
| 5.9 | Chrome / Edge / Firefox on Windows | Manual smoke test. |
| 5.10 | Demo path doc | URL sequence + what each page shows. |

---

## Phase 6 — UI: Report Cards (Frontend + Backend)

| # | Task | AC |
|---|---|---|
| 6.1 | `/students/` list view | Paginated table. |
| 6.2 | `/students/<id>/report/` per-student page | Renders full report. |
| 6.3 | Subjects grouped by section | core / elective / vocational. |
| 6.4 | Per-subject class stats | highest, lowest, average. |
| 6.5 | Overall total / average / position | Computed. |
| 6.6 | Form Master remark | Picked by average. |
| 6.7 | Principal remark | Picked by average. |
| 6.8 | CSS @page print rules | Ctrl+P → PDF. |
| 6.9 | `/students/print-all/` bulk print | All cards, page breaks. |
| 6.10 | Class filter on print-all | Dropdown. |

---

## Phase 7 — Configuration Pages + Migration seed (Frontend + Backend)

| # | Task | AC |
|---|---|---|
| 7.1 | C1 School Settings form | Edit + save. |
| 7.2 | C2 Grade Bands CRUD | Add/edit/delete. |
| 7.3 | C3 Remark Templates CRUD | Filter by role. |
| 7.4 | C4 Subject Catalog CRUD | Add/edit/delete, section, order. |
| 7.5 | Sample data seeded | `seed_demo` populates School singleton. |
| 7.6 | Sample Excel files in `samples/` | Two files committed. |
| 7.7 | Migration Specialist step | Walk-through doc for v1.0.0 → v1.1.0. |

---

## Phase 8 — QA Pass

| # | Task | AC |
|---|---|---|
| 8.1 | Happy-path demo | seed → upload → review → bulk import → print all. |
| 8.2 | Browser print smoke test | PDF reads correctly. |
| 8.3 | Sample data import | 100 students × 7 subjects round-trip. |
| 8.4 | Edge case sweep | Empty file, malformed file, dup-heavy file. |
| 8.5 | Cross-browser | Chrome / Edge / Firefox. |
| 8.6 | 360px responsive | All key pages. |
| 8.7 | Issue list | Spreadsheet of issues triaged. |

---

## Phase 9 — Hand-off & Runbook

| # | Task | AC |
|---|---|---|
| 9.1 | `README.md` | One-page overview. |
| 9.2 | `INSTALL.md` | Step-by-step. |
| 9.3 | Deployment notes | "How to back up the SQLite file." |
| 9.4 | Updated 1-page summary | Actual outcome. |
| 9.5 | Tag v1.0.0 | Git tag. |

---

## Total: 67 tasks across 9 phases.
