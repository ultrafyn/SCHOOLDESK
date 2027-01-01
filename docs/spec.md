# SchoolDesk — Product Specification (v1.0)

> A product of "what we are building, who it's for, what we are NOT building."
> Authors: Product Lead. Status: **LOCKED for Phase 1**.

---

## 1. What we are building

SchoolDesk is an **offline-first, single-laptop, single-SQLite** desktop-deployable
web app that runs the **end-of-term results workflow** for a single Nigerian
**Primary school** (pre-school → Basic 6).

It supports:

- **Bulk import** of student scores from the school's existing Excel
  templates (Format A — one subject per sheet, workbook may have multiple
  sheets consolidated by the exam officer).
- **Validation** of subject names, duplicates, and out-of-range scores with a
  review UI that lets the exam officer approve or reject each suggestion.
- **Per-student report cards** rendered as printable HTML pages (browser
  generates the PDF on Ctrl+P).
- **Bulk print** of all report cards in one go.
- **Configuration** of the school's branding, grade bands, remark templates,
  and subject catalog.

The single user-visible artefact is a Django web app that runs locally with
`python manage.py runserver`.

---

## 2. Who it's for

### Primary persona — **Exam Officer**

- Owns the school's quarterly results workflow.
- Receives paper/Excel CA sheets from ~10 form masters.
- Consolidates them into Excel, uploads to SchoolDesk, fixes typos, clicks
  "Generate Report Cards".
- Not a software engineer. Needs a forgiving, page-reload-driven UI.
- Sometimes works on a 360px-wide phone screen.

### Secondary persona — **Form Master**

- Enters CA scores into a form-master-style Excel workbook (Format A).
- Hands the workbook to the exam officer.
- Does not log in to SchoolDesk in v1.0.

### Tertiary persona — **Head Teacher / Principal**

- Reviews and signs off on printed report cards.
- Owns the School Settings (logo, motto, address, term, academic year; the
  school name is fixed as AUGMAT).
- Reads the audit log of imports.

### Quaternary persona — **ICT Admin**

- Deploys the software by cloning the repo, running `pip install`, running
  `migrate`, running `runserver`.
- Copies the SQLite file to a USB stick for backup.
- Re-seeds the demo data if needed.

### Non-personas — explicitly **not** for

- Secondary schools (this is a Primary v1.0; different exam scoring weights).
- Multi-school operators / SaaS / clouds.
- Parents (no parent portal in v1.0).
- Students (no student-facing UI in v1.0).

---

## 3. What we are NOT building (v1.0)

| Not building | Why |
|---|---|
| Multi-tenancy | The brief is explicit: one school, one laptop. |
| Authentication / user accounts | One laptop, one user (the exam officer). We add a single shared admin password in v1.1 if needed. |
| Parent portal / SMS / email | No internet at the school. |
| Cloud sync | No internet. |
| WYSIWYG report card designer | School-owners don't design report cards; the format is canonical. |
| Multi-language UI | English-only is sufficient for v1.0. |
| Mobile-app shell | Browser on the laptop is the shell. |
| Secondary school subjects (WAEC/NECO) | Different curriculum, defer to v2. |
| Real-time collaboration | Local single-user. |
| PDF generation libraries | Browser prints to PDF via CSS @page. |

---

## 4. Data model (locked)

The schema is **the fact table is `SubjectScore`**. Everything else is a
dimension, a rule, or an audit artefact.

### 4.1 Dimension: `School` (singleton)

| Field | Type | Notes |
|---|---|---|
| `school_name` | `CharField(120)` | Fixed as `AUGMAT`; not editable. |
| `logo` | `ImageField` | Fixed to `media/logos/augmatLogo.png`; not editable. |
| `motto` | `CharField(200)` | blank ok |
| `address` | `CharField(200)` | blank ok |
| `lga` | `CharField(100)` | Local Government Area, blank ok |
| `term` | `CharField(1)` | `1` / `2` / `3` |
| `academic_year` | `CharField(9)` | e.g. `2024/2025` |
| `term_ending_date` | `DateField` | nullable; appears on every report card header |
| `next_term_begins` | `DateField` | nullable; appears on every report card header |
| `average_age_of_class` | `DecimalField(4,1)` | nullable; global default; overridable per class via `ClassProfile`; final fallback is live DOB average per class |
| `no_of_pupils_in_class` | `PositiveIntegerField` | nullable; falls back to live count per class |

### 4.1b Override: `ClassProfile`

| Field | Type | Notes |
|---|---|---|
| `class_name` | `CharField(40)` (PK) | one of `SCHOOL_CLASSES` |
| `average_age_of_class` | `DecimalField(4,1)` | nullable; overrides `School.average_age_of_class` when set |

### 4.2 Dimension: `Student`

| Field | Type | Notes |
|---|---|---|
| `first_name` | `CharField(60)` | |
| `last_name` | `CharField(60)` | |
| `middle_name` | `CharField(60)` | blank ok |
| `class_name` | `CharField(40)` | one of `SCHOOL_CLASSES` (e.g. `PRIMARY FIVE`) |
| `admission_no` | `CharField(30)` | unique within school |
| `date_of_birth` | `DateField` | optional |
| `sex` | `CharField(1)` | `M` / `F` |
| `lga` | `CharField(100)` | blank ok |
| `year_enrolled` | `CharField(9)` | e.g. `2020/2021` |

### 4.3 Curriculum reference: `Subject`

| Field | Type | Notes |
|---|---|---|
| `name` | `CharField(80)` | unique |
| `code` | `CharField(10)` | unique blank |
| `section` | `CharField(10)` | `core` / `elective` / `vocational` |

### 4.4 Fact: `SubjectScore`

| Field | Type | Notes |
|---|---|---|
| `student` | `FK(Student)` | |
| `subject` | `FK(Subject)` | |
| `term` | `CharField(1)` | `1` / `2` / `3` |
| `academic_year` | `CharField(9)` | |
| `classwork` | `DecimalField(4,2)` | 0–10 |
| `homework` | `DecimalField(4,2)` | 0–10 |
| `first_assessment` | `DecimalField(4,2)` | 0–5 |
| `second_assessment` | `DecimalField(4,2)` | 0–5 |
| `exam_score` | `DecimalField(5,2)` | 0–70 |
| `total_ca` | property | `classwork + homework + first_assessment + second_assessment` |
| `total` | property | `total_ca + exam_score` (max 100) |

Unique constraint on `(student, subject, term, academic_year)` — supports
idempotent re-imports.

### 4.5 Rule: `GradeBand`

| Field | Type | Notes |
|---|---|---|
| `letter` | `CharField(2)` | `A` / `B` / `C` / `D` / `E` |
| `min_score` | `IntegerField` | inclusive |
| `max_score` | `IntegerField` | inclusive |
| `remark` | `CharField(60)` | `EXCELLENT` / `V.GOOD` / `GOOD` / `PASS` / `POOR` |
| `position_in_ranking` | `IntegerField` | 1 is best |

### 4.6 Rule: `RemarkTemplate`

| Field | Type | Notes |
|---|---|---|
| `role` | `CharField(20)` | `form_master` / `principal` |
| `min_average` | `IntegerField` | inclusive |
| `max_average` | `IntegerField` | inclusive |
| `remark_text` | `TextField` | |

### 4.7 Customisation: `SubjectOrder`

| Field | Type | Notes |
|---|---|---|
| `subject` | `OneToOneField(Subject)` | |
| `display_order` | `IntegerField` | |
| `section_group` | `CharField(20)` | optional override |
| `is_active` | `BooleanField` | default `True` |

### 4.8 Manual override: `ReportCardAdjustment`

A per-student override of any auto-computed value on the report card.
Used by the form master to correct auto grades or positions for a
specific student (e.g. an absent student who should be given a fixed
position) and to set free-text remarks that override the auto-picked
remark template.

| Field | Type | Notes |
|---|---|---|
| `student` | `FK(Student)` | cascade-delete |
| `subject` | `FK(Subject)` | nullable; NULL means "this applies to the overall row, not a single subject" |
| `term` | `CharField(1)` | `1` / `2` / `3` |
| `academic_year` | `CharField(9)` | |
| `kind` | `CharField(24)` | one of `grade`, `position`, `form_master_remark`, `principal_remark` |
| `value` | `CharField(200)` | the override value (e.g. `A` for `grade`, `3` for `position`, free text for remarks) |

Unique constraint on `(student, subject, term, academic_year, kind)`.

### 4.9 Cumulative view (year-end)

The per-student report card and the bulk print-all page also accept
`?term=cumulative&academic_year=YYYY/YYYY`. The view computes a
cumulative report in memory: it averages each per-component cell
(`classwork`, `homework`, `first_assessment`, `second_assessment`,
`exam_score`) across the terms that exist for that subject in the
year (terms 1/2/3; uses whatever terms are available — missing terms
don't block the view), re-derives the grade letter, and re-computes
subject and overall position against the same averaging applied to
every classmate.

`ReportCardAdjustment` overrides do NOT apply to the cumulative view
(`term` is constrained to `1`/`2`/`3`; cumulative is a synthesised
label, not a stored term).
Per-kind value validation lives in the adjustments view.

### 4.8 Audit: `ImportJob`

| Field | Type | Notes |
|---|---|---|
| `source_filename` | `CharField(255)` | |
| `imported_at` | `DateTimeField` | auto |
| `imported_by` | `CharField(80)` | free text v1.0 |
| `status` | `CharField(20)` | `success` / `failed` / `partial` |
| `student_count` | `IntegerField` | |
| `score_count` | `IntegerField` | |
| `error_count` | `IntegerField` | |
| `validation_issues_json` | `JSONField` | full snapshot |

### 4.9 Audit: `ValidationIssue`

| Field | Type | Notes |
|---|---|---|
| `import_job` | `FK(ImportJob)` | |
| `kind` | `CharField(40)` | `subject_name` / `duplicate_student` / `range_check` |
| `raw_value` | `TextField` | |
| `suggested_value` | `TextField` | blank ok |
| `confidence` | `DecimalField(3,2)` | 0.00–1.00 |
| `user_decision` | `CharField(20)` | `accepted` / `rejected` / `edited` / `auto` |

---

## 5. User journeys

### J1 — Bulk import (exam officer's daily flow)

1. Upload `xlsx` (Format A — one subject per sheet) via `/upload/`.
2. Backend parses, deduplicates, runs validation.
3. `/upload/review/` shows a preview + issue table.
4. User accepts/rejects/edits each suggestion. Pre-approve all auto-fixes is a single click.
5. Backend runs `bulk_import` in a single transaction.
6. Success page: `X students, Y scores imported. <link to ImportJob>`.

### J2 — Per-student report card

1. Navigate to Students → find student → click "Report Card".
2. Page renders with school header, demographics, subjects table grouped by section, per-subject totals/grades/positions, class statistics, overall total/average/position, form-master and principal remarks.
3. `Ctrl+P` prints to PDF.

### J3 — Bulk print all reports

1. Click "Print All Reports". Optional class filter.
2. All cards stacked in one HTML page; CSS `page-break-after: always` between students.
3. Single print job → stack of PDFs.

---

## 6. Configuration pages

| ID | Page | Fields |
|---|---|---|
| C1 | School Settings | fixed name and logo; term, academic_year, motto, address, lga |
| C2 | Grade Bands | letter, min, max, remark, position |
| C3 | Remark Templates | role, min_avg, max_avg, text |
| C4 | Subject Catalog | name, code, section, display_order, is_active |

All four are CRUD over the rule tables. No fancy editor.

---

## 7. Hard non-functional requirements

1. **No internet at runtime.** No CDN, no Google Fonts, no SaaS.
2. **Single SQLite file = single backup.** No Postgres, no MySQL.
3. **Deploy = `pip install -r requirements.txt && python manage.py migrate && python manage.py runserver`.**
4. **Sample data ships in the repo.** First-time user uploads a working example within 5 minutes.
5. **Browser print = PDF.** No PDF libraries. CSS @page does the work.
6. **Excel format is stable.** Schools have years of data; we read their files, not vice versa.

---

## 8. Defensible product calls (documented decisions)

| # | Question | Decision | Reason |
|---|---|---|---|
| DC-1 | Format A has 4 CA components (CW 0–5, HW 0–5, 1st 0–10, 2nd 0–10) and the data model has 4 matching fields (`classwork`, `homework`, `first_assessment`, `second_assessment`) with caps 10 / 10 / 5 / 5 | **Store each component as the form master entered it. No folding, no combining.** | The AUGMAT report card header displays the four components separately against caps of 10/10/5/5, so we need them separately in the data model. The workbook's per-cell caps (5/5/10/10) are the binding constraint on import; the model's per-field caps (10/10/5/5) are the wider target. A workbook value of 4 for Class Work is stored as `classwork=4` (4 ≤ 10). The two layouts intentionally overlap on the value range 0–5 so the form master's existing four-column muscle memory stays intact. |
| DC-2 | Format A may ship with multiple sheets (one subject per sheet) consolidated by the exam officer | **Iterate every sheet; each sheet becomes one ParsedRow with its own SUBJECT: header.** | Exam officer's reality is one workbook containing all subjects. |
| DC-3 | Class name in Format A is in `D3` | **Per-cell extraction from `D3`.** | Headers are the *only* reliable source. |
| DC-4 | Format A is one subject per sheet | **A single upload imports one subject per sheet. Multiple sheets in one workbook produce multiple subjects in a single import.** | Exam officer reality: one consolidated workbook contains many subjects. |
| DC-6 | School name in Format A is in `A1` but may vary | **Keep the app's school name fixed as `AUGMAT`; the workbook value is informational and is not imported.** | Report cards consistently use the school's fixed name. |
| DC-7 | "Term" header in Format A is empty in the sample | **Require the user to confirm term + academic year before import.** | We don't trust the header for the *authoritative* term; we use the form input. |
| DC-8 | "Year" / "Session" appears in `J3` in Format A with value `2024/2025` | **Parse as `academic_year`; if absent, prompt.** | |
| DC-9 | Duplicate student detection threshold | **SequenceMatcher ratio on `last_name + first_name` ≥ 0.85 within the same class.** | Spec-locked. |
| DC-10 | Subject name fuzzy thresholds | **≥0.92 auto-correct, 0.70–0.92 suggest, <0.70 block.** | Slightly stricter than the brief's 0.85/0.6 — fewer wrong auto-corrections. |
| DC-11 | CA upper bound | **0 ≤ CA ≤ 30 only as a sum; per-component ≤ 10.** | |
| DC-12 | Exam upper bound | **0 ≤ exam ≤ 70.** | |
| DC-13 | Total | **0 ≤ total ≤ 100.** | |
| DC-14 | Out-of-range policy | **Reject the row, do not coerce.** | A blank is treated as 0; a typo is rejected with a pointer. |
| DC-15 | Decimal precision | **Round to 2dp on import.** | |
| DC-16 | Re-imports | **Idempotent via `update_or_create` on `(student, subject, term, academic_year)`.** | |
| DC-17 | Office dependency | **openpyxl ≥ 3.1** (MIT, pure Python, no native deps). | |
| DC-18 | Distribution / packaging | **No Docker, no exe. Just `pip install -r requirements.txt`.** | |
| DC-19 | Concurrent single-user | **No optimistic locking. SQLite serialises writes; one user is enough.** | |
| DC-20 | Test framework | **pytest + pytest-django ≥ 8.x.** | |

---

## 9. Out-of-scope (Phase 8 may ship extras)

- Per-class position vs overall position (Phase 6 ships per-class).
- Subject ranking inside a class (Phase 6 ships per-subject position).
- Term-to-term progression charts (v2.0).
- Cumulative GPA / CGPA (v2.0).
- Pretty-printed barcodes / QR codes on report cards (v2.0).
