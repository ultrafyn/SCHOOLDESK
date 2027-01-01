# Phase 6 — UI: Report Cards (J2, J3)

## What shipped

- **Reporting service** (`results/services/reporting/report_card.py`)
  - `build_report(student, term, academic_year)` → dict
  - `build_class_reports(class_name, term, academic_year)` → list of dicts
  - `build_all_reports(term, academic_year)` → list of dicts
  - Computes per-subject totals, grades (via `GradeBand`), per-subject class statistics (high/low/avg), competition-ranked position-in-class, overall average, and per-role remarks (via `RemarkTemplate`).

- **Views** (`results/views/students.py`)
  - `student_report(request, student_id)` — renders a single report card
  - `print_all(request)` — renders all (or class-filtered) reports, one per page
  - `student_list(request)` — table with class filter dropdown + per-row "Report Card" + "Print all" button
  - `student_detail(request, student_id)` — detail page with "View Report Card" CTA

- **URLs** (`results/urls.py`)
  - `students/<int:student_id>/report/`
  - `students/print-all/`

- **Templates**
  - `templates/students/report.html` — full per-student report, school header, demographics, subjects grouped by section, class statistics, totals, remarks, print button
  - `templates/students/print_all.html` — bulk print with toolbar (term/year/class filter), one card per page via `page-break-after: always`
  - `templates/students/list.html` — class-filtered table with report + print-all links
  - `templates/students/detail.html` — student detail with "View Report Card" button
  - `templates/dashboard.html` — quick-action buttons for upload/students/print-all

- **Tests** (`results/tests/test_views/test_students.py`)
  - 13 new tests covering happy paths, empty states, 404, class filter, term query string, and link presence.

## Print-to-PDF

The templates include `@media print` rules that:
- Hide the `.no-print` toolbar / buttons
- Reset margins for paper
- Force `page-break-after: always` between cards in `print_all.html`

Browser → Print → "Save as PDF" produces the final artefact with no PDF library on the server.

## Test results

```
66 passed in 3.67s
```

- 13 new report-card view tests
- 53 prior tests still green (parsers, validation, importers, models, upload)

## Known constraints

- The view template doesn't render the logo if `school.logo` is empty — upload via C1 (Phase 7) to set.
- `request.GET.class` is used as a filter on `student_list` while `print_all` reads `request.GET.class_name`. The "Print all" link in the list template normalizes this correctly.
- Section regrouping comes from `subject.section` — order within a section is by `SubjectOrder.display_order` (falls back to name). If you reorder subjects in C4, the change is reflected on the next render.
- Per-subject "Position" uses competition ranking (1224) — ties get the same position.
- The report card's overall "Position" is computed across all students in the student's class that have scores for the same term/year. Students with no scores are excluded from the ranking pool.

## Next: Phase 7

Configuration pages (C1–C4) for School Settings, Grade Bands, Remark Templates, and Subject Catalog. Plus a migration seed that pre-populates GradeBand and Subject rows so the report card has data to grade on first run.
