# Install & Deploy Guide

SchoolDesk is a single-Django-process, single-SQLite-file web app. **No
Docker, no cloud, no internet.** All you need is Python 3.10+, `pip`, and
a folder.

## 1. System requirements

| Component | Requirement |
|---|---|
| Python | 3.10 or newer (tested with 3.11) |
| pip | any recent version |
| OS | Windows, macOS, Linux |
| Disk | ~50 MB for Python deps; the SQLite DB is small (kilobytes for the catalog, hundreds of KB to a few MB after a class import) |
| Display | any modern browser (Chrome / Edge / Firefox / Safari) |
| Network | **none required** at runtime |

## 2. Initial deploy (laptop install)

On Windows, install Python 3.10 or newer first, then double-click
`run_schooldesk.bat`. On its first run, the launcher creates the local
`.venv`, installs the dependencies, and prepares the database. Internet is
needed for that initial dependency install. The app runs locally afterward.
Do not copy `.venv` between laptops; the launcher rebuilds it if it is
missing or tied to a different Python installation.

For a manual install, or on macOS/Linux:

```bash
# clone the repo
cd /path/to/install
git clone <repo-url> schooldesk
cd schooldesk

# create a virtualenv (optional but recommended)
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# install deps
pip install -r requirements.txt

# apply schema + seed default catalog
python manage.py migrate

# run the server
python manage.py runserver
```

Open <http://127.0.0.1:8000/> and you should see the dashboard with
"Welcome to …" and a seeded School row.

## 3. First-time setup

The fresh DB ships with placeholder data:

- 5 grade bands (A/B/C/D/E)
- 19 subjects (Nigerian primary curriculum)
- 12 remark templates (form master + principal)
- 0 students / scores

Go to `/settings/`:

1. **School Settings** — the school name and logo are fixed as AUGMAT.
   Enter the motto, address, LGA, term, and academic year. Also set the
   **Term ending date**, **Next term begins date**, **Average age of class**,
   and **No. of pupils in class** — these appear on the report card header.
2. **Grade Bands** — review and edit the A–E range if your school uses
   different cut-offs (e.g. A+ for ≥80).
3. **Remark Templates** — edit the canned remarks to match your house style.
4. **Subject Catalog** — review; reorder subjects via "Display order".
   Inactive subjects are hidden from report cards.

## 4. First import

1. Collect Excel files from form masters. SchoolDesk accepts **Format A
   only** — one subject per sheet, with the workbook containing either
   one sheet or many (e.g. the exam officer consolidates all subjects
   for a class into one workbook with one sheet per subject).
2. Visit `/upload/`, drop the `.xlsx`, choose **Term** and **Academic Year**.
3. Click **Upload and validate**. The review page shows the parse preview
   and any validation issues (subject typos, out-of-range scores, duplicate
   students).
4. Approve, reject, or edit each suggestion. AUTO-fixed items can be
   batch-approved.
5. Click **Confirm import**. The whole thing is atomic — either it imports
   or it doesn't.
6. Visit `/students/` to verify.

## 5. Printing

### Per-student

Open `/students/<id>/report/`. The page has a **Print this report** button.
Use your browser's Ctrl+P. Set margin to "Default" and check "Background
graphics" so the coloured header prints.

### PDF export

Each report card has a **Download PDF** button. PDF export uses
**WeasyPrint**, which requires GTK3 runtime libraries (libpango, libcairo)
on the host.

- **Windows:** install MSYS2 and run `pacman -S mingw-w64-x86_64-pango`,
  or use the GTK3 installer from gtk.org. Then `pip install weasyprint`.
- **macOS:** `brew install pango cairo libffi gdk-pixbuf` then
  `pip install weasyprint`.
- **Linux:** `apt install libpango-1.0-0 libpangoft2-1.0-0` (Debian/Ubuntu)
  or your distro's equivalent.

If WeasyPrint is unavailable, the in-browser **Print this report** button
still produces a PDF via the browser's "Save as PDF" option.

### Bulk

Open `/students/print-all/` (optionally with `?class_name=Primary Five`).
The page renders one card per page. One print job produces a stack of PDFs.

## 6. Backup

The **entire** database is one file: `db.sqlite3`. Copy it to a USB drive
or networked folder daily. Don't copy the live file while the server is
running — use `sqlite3 db.sqlite3 .backup /path/to/copy.db.sqlite3` for a
hot backup, or stop the server and copy.

To **restore** from backup, simply replace `db.sqlite3` with the backup copy
and re-start the server.

## 7. Upgrading

The schema migrations are version-controlled. To upgrade:

```bash
git pull
pip install -r requirements.txt --upgrade
python manage.py migrate
python manage.py runserver
```

If a migration adds a new required column, the seed migration will fill in
defaults.

## 8. Troubleshooting

### "Invalid HTTP_HOST" / "DisallowedHost"

Edit `schooldesk/settings.py`, find `ALLOWED_HOSTS`, and add the hostname
you're serving on (e.g. `192.168.1.50`).

### "OperationalError: no such table"

You forgot `python manage.py migrate`. Run it.

### Scores imported as wrong subject

Run `/upload/review/` and inspect the subjects list. Schools sometimes
spell subjects differently. Either:

1. Edit the canonical subject name in `/settings/subjects/` to match, or
2. Add the school's spelling as a new Subject, or
3. Open the review page, reject the auto-correction, and manually edit.

### Print is blank or misses the logo

In your browser's print dialog, enable **Background graphics** (Chrome's
"Background graphics" / Edge's "Background graphics"). The school logo
only appears if uploaded in `/settings/`.

## 9. Unattended / kiosk install

For deployment on a laptop that boots straight into SchoolDesk:

1. Create a Windows / Linux user that auto-starts a `runserver` script
   on login.
2. Set the browser homepage to `http://127.0.0.1:8000/` and run in
   fullscreen / kiosk mode.
3. Pin the printer drivers.

## 10. Sample files

One example Excel file lives in `samples/`:
- `samples/PRIMARY 5.xlsx` — 7-sheet Format A workbook (English, Mathematics,
  Basic Science & Tech, PVS, Religion, National Values, CCA) for one class

This is the seed input for the demo path documented in
`docs/demo-path.md`.
