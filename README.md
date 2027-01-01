# SchoolDesk

> Single-laptop, offline-first, Django-powered term-end results workflow for
> a Nigerian Primary school.

SchoolDesk ingests termly results from the school's existing Excel templates,
validates them with a review UI, and produces printable report cards. The
single user-visible artefact is a Django web app that runs locally with
`python manage.py runserver` on a school laptop — no internet required.

---

## What this is

A self-contained web app for the exam officer's end-of-term workflow:

| Step | Where |
|---|---|
| 1. Upload `xlsx` (Format A — one subject per sheet; workbook may have multiple sheets) | `/upload/` |
| 2. Review subjects + scores + issues | `/upload/review/` |
| 3. Confirm → atomic write | `/upload/confirm/` |
| 4. Browse students | `/students/` |
| 5. Print one report card | `/students/<id>/report/` |
| 6. Print every student's card | `/students/print-all/` |
| 7. Configure school / grades / subjects / remarks | `/settings/` |

The browser's **Print → Save as PDF** is the only PDF output. No PDF library
is used.

## Hard constraints

- **Offline.** No CDN, no SaaS APIs, no Google Fonts.
- **Single SQLite file.** That *one file* is the entire backup.
- **Deploy =** `pip install -r requirements.txt && python manage.py migrate && python manage.py runserver`. No Docker.
- **Sample data ships in the repo.** First-time user can run a working import
  within 5 minutes of cloning.
- **Browser print = PDF.** CSS `@page` rules do the work.

## Quick start

On Windows, install Python 3.10 or newer and double-click
`run_schooldesk.bat`. On first run it creates the virtual environment and
installs dependencies (internet is needed for this setup).

For a manual setup:

```bash
git clone <repo>
cd SCHOOLDESK
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open <http://127.0.0.1:8000/>, click **Upload**, drop
`samples/PRIMARY 5.xlsx`, set term + year, click **Upload and
validate**, review, click **Confirm import**, then visit `/students/` and
`/students/print-all/`.

## Running tests

```bash
pip install -r requirements.txt
pytest
```

89 tests, including:

- 30+ parser / validator / importer tests
- 13 per-student report view tests
- 20 configuration page tests
- 3 regression tests for the subject-name fuzzy-match bug

## Documentation

- `docs/spec.md` — product spec (locked)
- `docs/excel-format.md` — pixel-perfect Excel format A- `docs/data-model.md` — schema reference
- `docs/architecture.md` — Django app split, deps, layout
- `docs/parser-contract.md`, `docs/validation-flow.md`, `docs/import-api.md`
- `docs/roadmap.md` — 9-phase plan, 67 tasks
- `docs/demo-path.md` — URL-by-URL walk-through
- `docs/phase-{6,7,8}-*.md` — per-phase hand-off reports

## Project layout

```
schooldesk/                  Django project package
results/                     The single Django app
├── models.py                9 entities
├── views/                   dashboard / upload / students / config
├── services/
│   ├── parsers/             Format A parser (multi-sheet) + format auto-detect
│   ├── validation/          subject match / duplicate check / range check / orchestrator
│   ├── importers/           bulk_importer (transaction.atomic)
│   └── reporting/           report_card builder
├── templates/               base + dashboard + upload + students + config
├── migrations/              0001 schema, 0002 seed default data
├── tests/                   pytest fixtures + view tests + unit tests
├── management/commands/     seed_demo (also runs as migration)
└── static/css/              app.css + print.css (no frameworks)
```

## Who this is for

The exam officer is the primary user. The form master hands Excel files to
the exam officer. The principal signs off on report cards. The ICT admin
clones the repo, runs `migrate`, copies the SQLite file for backup.

It is **not** for parents, students, multi-school operators, or anyone who
needs a parent portal, real-time collaboration, or internet connectivity.
