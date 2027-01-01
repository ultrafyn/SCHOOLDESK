# Architecture — SchoolDesk v1.0

## 1. High-level shape

A single Django process. SQLite. Server-rendered HTML. Vanilla CSS. A
handful of vanilla-JS handlers. No frontend build step. No API layer (the
UI talks to views directly via standard POST forms and one JSON endpoint
for the review page).

```
┌──────────────────────────────────────────────────────────────┐
│ Browser (Chrome / Edge / Firefox)                           │
│  - /upload/         (form POST)                             │
│  - /upload/review/  (fetch preview JSON, then POST confirm) │
│  - /students/...    (form POST/PDF)                         │
│  - /settings/...    (form POST)                             │
└──────────────────────────────────────────────────────────────┘
                │  HTTP (no JS framework)
                ▼
┌──────────────────────────────────────────────────────────────┐
│ Django (runserver) — single process                         │
│                                                              │
│  results.views  ← shorthand below                           │
│  ┌────────────────────────────────────────────────────────┐  │
│  │ upload        →  parsers.*  →  validation.orchestrator  │  │
│  │ review        →  importers.bulk_importer               │  │
│  │ students.*    →  ORM aggregations                      │  │
│  │ settings.*    →  CRUD over School / GradeBand / etc.   │  │
│  └────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
                │
                ▼
        SQLite single file (db.sqlite3)
```

## 2. Django app split

We use **one** Django app — `results` — and partition by Python module
beneath it. This is the right shape for a single-purpose app of this size.

```
schooldesk/                  ← Django project package
├── settings.py
├── urls.py                  ← routes to results.urls
├── wsgi.py
├── asgi.py
└── manage.py

results/                     ← Django app
├── models.py                ← all 9 entities
├── views/
│   ├── __init__.py
│   ├── dashboard.py         ← home / index
│   ├── upload.py            ← J1
│   ├── students.py          ← J2, J3
│   ├── settings_pages.py    ← C1 .. C4
│   └── api.py               ← JSON endpoints (preview, confirm)
├── urls.py
├── forms.py                 ← explicit Django forms
├── admin.py                 ← Django admin (optional, v1.0 enabled)
├── services/
│   ├── parsers/
│   │   ├── __init__.py
│   │   ├── detect.py        ← auto-detect format
│   │   ├── format_a.py      ← Format A parser (multi-sheet workbook)
│   │   ├── format_b.py      ← (legacy; not exposed via /upload/)
│   │   └── common.py        ← shared types, error type
│   ├── validation/
│   │   ├── __init__.py
│   │   ├── subject_match.py
│   │   ├── duplicate_check.py
│   │   ├── range_check.py
│   │   └── orchestrator.py
│   ├── importers/
│   │   ├── __init__.py
│   │   └── bulk_importer.py
│   └── reporting/
│       ├── __init__.py
│       ├── report_card.py   ← builds the dict for a single student
│       └── class_stats.py
├── management/
│   └── commands/
│       ├── seed_demo.py
│       └── make_sample_xlsx.py
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── upload/
│   │   ├── form.html
│   │   └── review.html
│   ├── students/
│   │   ├── list.html
│   │   ├── report.html
│   │   └── print_all.html
│   └── settings/
│       ├── school.html
│       ├── grade_bands.html
│       ├── remarks.html
│       └── subjects.html
├── static/
│   └── css/
│       ├── reset.css        ← ~30 lines
│       ├── app.css
│       └── print.css        ← @page rules
├── migrations/
│   └── 0001_initial.py
└── tests/
    ├── conftest.py
    ├── fixtures/
    │   ├── format_a_good.xlsx
    │   └── format_a_with_typos.xlsx
    ├── test_parsers/
    │   ├── test_format_a.py
    │   └── test_detect.py
    ├── test_validation/
    │   ├── test_subject_match.py
    │   ├── test_duplicate_check.py
    │   ├── test_range_check.py
    │   └── test_orchestrator.py
    ├── test_importers/
    │   └── test_bulk_importer.py
    ├── test_views/
    │   ├── test_upload.py
    │   ├── test_review.py
    │   ├── test_students.py
    │   └── test_settings.py
    └── factories.py
```

## 3. Third-party dependencies (version-pinned)

```
Django==5.0.6
openpyxl==3.1.2
Pillow==10.3.0          # logo upload
pytest==8.2.0
pytest-django==4.8.0
```

Standard library only otherwise (`difflib.SequenceMatcher`, `dataclasses`,
`pathlib`, `json`, `datetime`, `decimal`).

No:
- `rapidfuzz` (difflib is enough for v1.0; we trade 2x speed for one fewer
  C extension).
- `pandas` (overkill — openpyxl is direct).
- `reportlab` / `weasyprint` (browser prints to PDF).
- `gunicorn` / `uvicorn` (runserver is the deployment story).
- Tailwind / Bootstrap / any CSS framework.
- A frontend bundler.

## 4. Settings highlights

```python
# schooldesk/settings.py
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}
DEBUG = True   # production is "runserver" on a laptop; no DEBUG=False
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "results",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
USE_TZ = True
TIME_ZONE = "Africa/Lagos"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
```

## 5. URL map

```
/                              dashboard
/upload/                       form
/upload/review/                review post-parse
/upload/confirm/               idempotent confirm
/students/                     list
/students/<id>/                detail
/students/<id>/report/         printable report
/students/print-all/           bulk print
/settings/school/              C1
/settings/grade-bands/         C2
/settings/remarks/             C3
/settings/subjects/            C4
/admin/                        Django admin
/media/...                     uploaded logos
/static/...                    CSS
```

## 6. Data flow for J1 (Bulk import)

```
[Excel file]
   │
   ▼  upload view parses
[parsers.detect] → fmt A
   │
   ▼  parser returns ParsedFile
       (class_name, [(student_name, {subject: (c1, c2, c3, ex)})])
   │
   ▼  validation orchestrator
       ├── subject_match  →  Issues
       ├── duplicate_check → Issues
       └── range_check   →  Issues
   │
   ▼  ValidationResult
       (auto_fixes, suggestions, blocks)
   │
   ▼  review view renders preview + issues
   │
   ▼  user POSTs decisions
   │
   ▼  bulk_importer (transaction.atomic)
       ├── upsert Students
       ├── upsert Subjects (for new)
       ├── upsert SubjectScore
       └── create ImportJob + ValidationIssue
   │
   ▼  success page
```

## 7. Failure handling

- **Parser**: never raises an unhandled exception. All errors are
  `ParseError(row, column, msg)` instances. The view catches and renders a
  red banner.
- **Validator**: returns a dataclass. No exceptions during validation.
- **Importer**: wraps everything in `transaction.atomic()`. Any exception
  triggers full rollback. The view returns a 500 page with a clear message
  and the traceback saved to the `ImportJob` `validation_issues_json`.
- **Browser**: JS-free. The review page uses a `<form>` with checkboxes for
  each row. Failures → page reload with errors at the top.

## 8. Print pipeline

- The report card view renders a single HTML page with print-specific CSS.
- A print-all view renders a `{% for student in students %}<div class="card">...</div>{% endfor %}`.
- `print.css` declares `@page { size: A4; margin: 1.5cm; }` and
  `.card { page-break-after: always; }`.
- The user hits Ctrl+P → "Save as PDF".
- No `Content-Disposition: attachment` shortcuts — we let the OS handle it.

## 9. Why this shape

- **One app, one SQLite, one process** matches the brief.
- **Services/ subpackage** keeps parsers and validators testable in
  isolation (no Django runtime needed).
- **Templates/ static/ co-located** with the app makes deployment a
  `git clone && pip install` away.
- **No frontend build step** matches the "no internet" constraint. CSS is
  served as-is.

## 10. Things we are NOT doing (and why)

- **No REST API**: this is a single-user app; form POSTs are enough.
- **No async**: `runserver` handles SQLite fine for ~1,000 students.
- **No Celery**: no jobs to defer.
- **No Docker**: `pip install` is the deployment.
- **No auth**: one user on one laptop. If we ever need passwords, we add
  Django's `admin` password gate in v1.1.
- **No migrations plugin**: Django's migrations are sufficient.
