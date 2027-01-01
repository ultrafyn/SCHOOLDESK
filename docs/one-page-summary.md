# SchoolDesk — One-Page Summary

**Outcome after 9 phases.** The brief is fully delivered.

## Who

- **Primary user:** Exam officer (handles ~10 form masters' CA sheets, consolidates them, runs the workflow on a school laptop)
- **Secondary user:** Head Teacher / Principal (signs off on printed report cards)
- **Tertiary user:** ICT admin (deploys, backs up, restores)

## What

A Django web app on a single laptop that:

- Imports termly results from Format A Excel files (one subject per sheet; workbook may have multiple sheets)
- Validates subjects, scores, and duplicates with a review UI the exam officer can override
- Renders per-student report cards and bulk printable stacks
- Configures school branding, grade bands, remark templates, and subject catalog

## What we are not building

- Multi-tenant / SaaS / cloud sync
- Authentication (one laptop = one user)
- Parent portal, SMS, email
- WYSIWYG report-card designer
- Multi-language UI
- Mobile-app shell

## Hard constraints (all satisfied)

| # | Constraint | Status |
|---|---|---|
| 1 | No internet at runtime | ✅ All CSS is local, no CDNs |
| 2 | Single SQLite file = single backup | ✅ `db.sqlite3` is the entire state |
| 3 | Deploy = `pip install && migrate && runserver` | ✅ No Docker, no external services |
| 4 | Sample data ships in repo | ✅ `samples/` + migration seed |
| 5 | Browser print = PDF | ✅ CSS `@page` rules; no PDF library |
| 6 | Excel format is stable | ✅ Format A and B parsers only read; we never write back to the school's files |

## Deliverables

| Doc | What |
|---|---|
| `README.md` | Project overview + quick start |
| `INSTALL.md` | Step-by-step deploy + backup + troubleshooting |
| `docs/runbook.md` | Day-to-day ops for ICT admin |
| `docs/spec.md` | Product spec (locked) |
| `docs/roadmap.md` | 9 phases, 67 tasks |
| `docs/architecture.md` | App split, deps, layout |
| `docs/data-model.md` | Schema reference |
| `docs/parser-contract.md` | Parser Python type hints |
| `docs/validation-flow.md` | Orchestrator ↔ UI |
| `docs/import-api.md` | Worked importer example |
| `docs/excel-format.md` | Pixel-perfect Excel A |
| `docs/demo-path.md` | URL-by-URL walk-through |
| `docs/phase-{6,7,8}-*.md` | Per-phase hand-off |

## Test results

89 tests, ~4-second runtime:

```
test_importers/.....   test_models/.......  test_validation/...
test_views/test_config.py (20)
test_views/test_students.py (13)
test_views/test_upload.py (4)
test_parsers/test_format_a.py (11)
test_parsers/test_detect.py (3)
```

Coverage includes:

- Parser happy-path and edge cases (text-in-score, blanks, formulas, out-of-range)
- Subject name fuzzy matching (3 regression tests for the BASIC SCIENCE / AGRICULTURAL SCIENCE bug)
- Duplicate student detection
- Range checks for CA / exam / total
- Atomic importer rollback on mid-import failure
- All 4 configuration pages CRUD
- All report-card routes (per-student + bulk)
- Upload / review / confirm round-trip
- Idempotent re-import

## Bugs found in QA

- **CRITICAL:** Subject-name fuzzy match spuriously auto-corrected `BASIC SCIENCE` → `Agricultural Science`. Fixed by replacing `token_best` with token-set Jaccard + token-sorted LCS, gated by `score ≥ 0.80` and excluding identical token pairs.
- **MEDIUM:** Stale `views.py` and `tests.py` stubs from `startapp` removed.
- **LOW:** `ALLOWED_HOSTS` extended with `testserver`.
- **LOW:** `seed_demo` management command and migration seed lists aligned.

All fixes shipped with regression tests.

## Ship it

```bash
git init
git add .
git commit -m "SchoolDesk v1.0"
git tag v1.0.0
```

SchoolDesk is ready.