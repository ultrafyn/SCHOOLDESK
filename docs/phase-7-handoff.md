# Phase 7 — Configuration Pages (C1–C4) + Migration Seed

## What shipped

- **Migration seed** (`results/migrations/0002_seed_initial_data.py`)
  - 6 grade bands (A–F, with rank, score range, and remark)
  - 19 subjects covering typical Nigerian primary subjects
  - 12 remark templates (5 form-master, 5 principal, each tied to an average range)
  - SubjectOrder rows for display ordering on report cards
  - Idempotent (`update_or_create`); skips the test DB to avoid colliding with test fixtures

- **Views** (`results/views/config.py`)
  - `school_settings` — edit the singleton School (name, motto, logo, term, year, etc.)
  - `grade_band_list` / `grade_band_edit` / `grade_band_delete` — full CRUD over grade bands
  - `remark_list` / `remark_edit` / `remark_delete` — full CRUD over remark templates
  - `subject_list` / `subject_edit` / `subject_delete` — full CRUD over subjects (with display order)

- **URLs** (`results/urls.py`)
  - 14 new routes under `/settings/`

- **Templates** (`templates/config/`)
  - `school_settings.html` — singleton edit form with logo upload + nav to sub-pages
  - `grade_band_list.html` / `grade_band_edit.html`
  - `remark_list.html` / `remark_edit.html`
  - `subject_list.html` / `subject_edit.html`
  - All extend `base.html`, use vanilla CSS, include CSRF protection

- **Top-nav updated** — `templates/base.html` now has a "Settings" link

- **Tests** (`results/tests/test_views/test_config.py`)
  - 20 new tests covering happy paths, invalid input rejection, delete, navigation, navigation linking
  - Full suite: **86 passed** (66 prior + 20 new)

## UX notes

- All forms are page-reload-driven (no JS frameworks — keeps with the project rule)
- Invalid input redirects back with a Django messages error
- Logo upload accepts any image; current logo is shown as a download link if present
- Subject edit auto-creates the matching `SubjectOrder` row (so display order is editable from the same page)
- All delete actions require explicit POST + CSRF + a JS `confirm()` prompt

## Validation rules

- **School settings**: silently ignores invalid term (out of 1/2/3), keeps existing
- **Grade bands**: rejects `min > max` or ranges outside `[0, 100]`; redirects back
- **Remarks**: rejects role outside `form_master` / `principal`; empty remark text; out-of-range averages
- **Subjects**: rejects empty name; section defaults to `core` if invalid

## Test isolation

The seed migration detects whether it's running under the test runner (via `sys.argv` checking for `pytest` or `test`) and skips itself. This means:
- `python manage.py migrate` (real deploy) → seeds GradeBands, Subjects, Remarks
- `pytest` (test run) → empty DB, tests create exactly the fixtures they need

## Known constraints

- Logo upload does not enforce max dimensions; school IT should pre-crop
- Subject deletion is hard-delete (cascade through SubjectOrder and SubjectScore); no soft-delete in v1.0
- No bulk-edit UI for subjects (e.g. mass re-ordering). Display order is editable per-subject via the edit form
- No "add multiple grade bands" UI — one-at-a-time only. Acceptable for v1.0 (typically a school adds all bands once)

## Next: Phase 8

QA pass — full end-to-end smoke tests, fix any rough edges, verify the demo path documented in `docs/demo-path.md`.