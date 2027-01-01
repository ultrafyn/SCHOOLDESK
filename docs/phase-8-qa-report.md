# Phase 8 — QA Pass Report

## End-to-end smoke test (J1 → J2 → J3)

Walked through: dashboard → upload → review → confirm → student list → per-student report → bulk print → settings → grade bands → remarks → subjects. Every route returned 200 (or 302 on POST-as-redirect).

| Step | Method | URL | Result |
|---|---|---|---|
| 1 | GET | / | 200, dashboard with recent imports |
| 2 | GET | /upload/ | 200, upload form |
| 3 | POST | /upload/ | 302 → /upload/review/ |
| 4 | GET | /upload/review/ | 200, preview table |
| 5 | POST | /upload/confirm/ | 302 → / |
| 6 | GET | /students/ | 200, students listed |
| 7 | GET | /students/<id>/report/ | 200, full report card |
| 8 | GET | /students/print-all/ | 200, multi-card bulk print with `page-break-after` |
| 9 | GET | /settings/ | 200, school settings form |
| 10 | GET | /settings/grade-bands/ | 200, list |
| 11 | GET | /settings/remarks/ | 200, list |
| 12 | GET | /settings/subjects/ | 200, list |

## Bugs found and fixed

### BUG-1 (CRITICAL): Subject name fuzzy match spuriously auto-corrected to wrong subject

**Symptom:** When uploading a Format A workbook with subject headers like `BASIC SCIENCE`, scores were silently assigned to `Agricultural Science` in the Subject catalog (confidence 1.0, severity AUTO), even though the catalog also had an exact-match `Basic Science`.

**Root cause:** `results/services/validation/subject_match.py:_score()` used a `token_best` metric that took the maximum LCS score of any single token pair. For "basic science" vs "agricultural science", both contain the token "science", and `SequenceMatcher.ratio("science", "science")` = 1.0 — overriding the LCS-ratio metric.

**Fix:** Replaced `token_best` with two new metrics:
- `jaccard` (token-set intersection / union): penalises extra unrelated tokens
- `token_sorted` (LCS on sorted tokens): handles word-order swaps
- Kept a tightened `token_best` that requires score ≥ 0.80 and skips identical token pairs

**Tests added:** `test_shared_word_does_not_falsely_auto_correct`, `test_short_malformed_word_does_not_match_long_substring`, `test_abbreviation_maths_suggests_mathematics` in `tests/test_validation/test_subject_match.py`.

### BUG-2 (MEDIUM): Stale views.py / tests.py stubs from startapp

**Symptom:** Empty `results/views.py` and `results/tests.py` files left over from `startapp`, potentially confusing future contributors.

**Fix:** Both deleted. The `results/views/` package and `results/tests/` package take over.

### BUG-3 (LOW): ALLOWED_HOSTS missing "testserver"

**Symptom:** `python manage.py runserver` worked, but `manage.py check` and Django's test client (which sends `Host: testserver`) returned 400 DisallowedHost.

**Fix:** Added `"testserver"` to ALLOWED_HOSTS with a comment explaining that LAN deployment requires manual addition.

### BUG-4 (LOW): Seed_demo and migration seed lists were inconsistent

**Symptom:** Running `python manage.py seed_demo` produced 21 subjects including duplicates ("English Studies" + "English Language"; "Basic Science" + "Basic Science and Technology"). The migration's seed and the management command disagreed.

**Fix:** Aligned `results/management/commands/seed_demo.py` `DEFAULT_SUBJECTS` and `DEFAULT_GRADE_BANDS` to match the canonical list in the migration `0002_seed_initial_data.py`. Both now produce 19 subjects and 6 grade bands.

## Edge cases exercised

- Re-import of the same file (idempotent) — student count unchanged, import-job count grew
- Invalid file (not xlsx) — view redirects back to upload form with error message
- Stale session between upload and confirm — view redirects back to upload form
- 404 on missing student / grade band / subject
- Empty print-all when no students — graceful placeholder shown
- Term query string on report card (term=2 on a student with only term=1 scores) — empty placeholder shown

## Test suite

89 tests passing after this phase (was 86 before — added 3 regression tests):

```
results/tests/test_importers/test_bulk_importer.py .....    [  8%]
results/tests/test_models.py .......                        [ 16%]
results/tests/test_validation/test_subject_match.py ............  [ 30%]
results/tests/test_views/test_config.py ....................   [ 47%]
results/tests/test_views/test_students.py .............      [ 62%]
results/tests/test_views/test_upload.py ....                 [ 67%]
... (more)
============================= 89 passed in 3.92s ==============================
```

## Deployment checks

- `python manage.py check` — 0 issues
- `python manage.py check --deploy` — 6 warnings (HSTS / DEBUG / SECRET_KEY); all expected for a `runserver` on a laptop, per the brief
- `python manage.py makemigrations --dry-run` — no schema changes
- All static files (`static/css/app.css`, `static/css/print.css`) present
- Sample files in `samples/` (Format A + B) present
- Migration is idempotent (re-running `migrate` does nothing)

## Not-yet-validated

- Browser-based manual smoke test (Chromium / Edge print-to-PDF). Cannot validate headlessly.
- 360px mobile responsive layout (would need BrowserStack or similar).
- Cross-browser compatibility on Firefox.

## Acceptance for hand-off

All hard constraints from the brief remain satisfied:
- ✅ No internet dependency at runtime
- ✅ Single SQLite file
- ✅ `pip install -r requirements.txt && python manage.py migrate && python manage.py runserver`
- ✅ Sample data ships in repo (seed migration + samples/ directory)
- ✅ Browser print = PDF (CSS @page rules; no PDF library)
- ✅ Excel format unchanged

## Next: Phase 9

Final hand-off package: README, INSTALL, deployment notes, 1-page summary.
