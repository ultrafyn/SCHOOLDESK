# Demo Path — J1 Bulk Import

The end-to-end flow the exam officer walks through.

## URL sequence

```
GET  /                              home / dashboard
GET  /upload/                       upload form
POST /upload/                       upload form → /upload/review/
GET  /upload/review/                preview + issues
POST /upload/confirm/               bulk_importer → / (with success message)
GET  /students/                     students list (now populated)
GET  /students/<id>/                per-student stub (Phase 6 fills this)
```

## What each page shows

### `/` (home)

```
┌─────────────────────────────────────────────────────────┐
│ SchoolDesk                                              │
│ [Home] [Upload] [Students]                              │
├─────────────────────────────────────────────────────────┤
│ Welcome to AUGMAT                                         │
│ Current term: 1 · Academic year: 2024/2025              │
│                                                         │
│ Recent imports                                          │
│  File           When           Students  Scores  Status │
│  results.xlsx   2024-09-15     24        168     success│
│  …                                                      │
└─────────────────────────────────────────────────────────┘
```

### `/upload/`

```
┌─────────────────────────────────────────────────────────┐
│ Upload results                                          │
│ Pick the Excel file (Format A — one subject per sheet).  │
│                                                         │
│ ┌─────────────────────────────────────────────────────┐ │
│ │   Drop your .xlsx here or click to choose           │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ Term:    [First ▼]                                      │
│ Year:    [2024/2025      ]                              │
│ By:      [Exam Officer    ]                            │
│                                                         │
│              [ Upload and validate ]                    │
└─────────────────────────────────────────────────────────┘
```

Clicking the box opens the OS file picker; dragging a `.xlsx` onto it
populates the box.

### `/upload/review/`

```
┌─────────────────────────────────────────────────────────┐
│ Review: results.xlsx                                    │
│ Term 1 · Academic year 2024/2025                        │
│                                                         │
│ What we found                                           │
│  Sheet / Class    Students  Subjects                    │
│  PRIMARY 5         24        Mathematics, English, …    │
│                                                         │
│ Auto-corrections (0)                                    │
│  — nothing to auto-correct —                            │
│                                                         │
│ Suggestions to review (1)                               │
│  Decision  From          Suggested    Confidence        │
│  [Accept▼] MATHEMATICS  Mathematics  0.625             │
│                                                         │
│ Blocking issues (0)                                     │
│                                                         │
│            [ Confirm import ]   [ Cancel ]              │
└─────────────────────────────────────────────────────────┘
```

If blocking issues exist, the Confirm button is disabled and an error
banner appears.

### After Confirm → back to `/`

A green banner: *"Imported 24 students and 168 scores from results.xlsx."*

The students list now has 24 rows.

## How the underlying services collaborate

```
User uploads file
        │
        ▼
   upload_form POST
        │
        ├──→ parsers.parse()                  ← ParsedFile
        ├──→ validation.orchestrator.run()    ← ValidationResult
        │
        ▼
session[SESSION_KEY] = {saved_path, validation, …}
        │
        ▼
   redirect → /upload/review/
        │
        ▼
review.html renders three tables from state.validation
        │
        ▼
User clicks Confirm
        │
        ▼
upload_confirm POST
        │
        ├──→ parsers.parse()                  ← re-parse from saved_path
        ├──→ validation.orchestrator.run()    ← ValidationResult (re-computed)
        ├──→ importers.bulk_importer.bulk_import(...)
        │      └── transaction.atomic():
        │           ├── upsert Students
        │           ├── upsert Subjects
        │           ├── upsert SubjectScore
        │           ├── create ImportJob
        │           └── create ValidationIssue rows
        │
        ▼
   redirect → /    with success message
```

The session state never persists the parsed file — only the summary and
the validation outcome. We re-parse from disk on confirm to avoid
serialising the whole `ParsedFile` into the session cookie.

## Edge cases handled

- **No file selected** → red banner "No file uploaded." on the form.
- **Bad file** (not a zip, wrong signature, etc.) → red banner with the
  underlying exception class and message; back to upload form.
- **No DB match for the catalog** (School hasn't run `seed_demo`) → the
  /upload/review page shows every subject as BLOCK.
- **Session expires** between upload and confirm → user is bounced back
  to `/upload/` with a friendly "Upload state expired" message.

## Manual smoke test (5 minutes)

```bash
# 1. Fresh DB
rm -f db.sqlite3
python manage.py migrate
python manage.py seed_demo

# 2. Start server
python manage.py runserver

# 3. In a browser:
#    - Open http://127.0.0.1:8000/
#    - Click Upload
#    - Drag samples/PRIMARY 5.xlsx onto the dropzone
#    - Pick term 1, year 2024/2025
#    - Click "Upload and validate"
#    - Review the issues
#    - Click "Confirm import"
#    - See the green success banner
#    - Visit /students/ to see the imported students
```
