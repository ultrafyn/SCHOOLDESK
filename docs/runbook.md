# SchoolDesk — Operations Runbook

This is the doc you keep on the school's ICT admin's laptop. It covers the
"what do I do when…" scenarios.

## Daily operations

### Before school opens

- Plug in the laptop.
- Start the `runserver` (or have it auto-started on boot).
- Confirm the homepage loads.

### Term-end workflow

1. Collect Format A sheets from each form master (one subject per sheet).
2. Optionally consolidate into a single workbook (one sheet per subject,
   e.g. `PRIMARY 5.xlsx`). The school does this themselves in Excel;
   SchoolDesk does not generate it.
3. Walk through `/upload/ → /upload/review/ → /upload/confirm/`.
4. Print all report cards from `/students/print-all/`.
5. File the audit trail: each import records an `ImportJob` row visible on
   the dashboard.

## Backup strategy

The whole database is `db.sqlite3`. There is no replication; the file is
the only state.

### Hot backup

While the server is running:

```bash
sqlite3 db.sqlite3 ".backup '/path/to/backup-YYYY-MM-DD.db.sqlite3'"
```

`sqlite3.exe` ships with Python on Windows; on Linux install the
`sqlite3` package.

### Cold backup

Stop the server, copy the file, restart:

```bash
# Linux
pkill -f "manage.py runserver"
cp db.sqlite3 /mnt/usb/db-YYYY-MM-DD.sqlite3
python manage.py runserver &
```

### Restore

Replace `db.sqlite3` with the backup, then restart. No data migration is
needed.

```bash
cp /mnt/usb/db-2025-01-15.sqlite3 db.sqlite3
python manage.py runserver
```

### Backup retention

- Daily backup for the duration of the term.
- One backup per week for the academic year.
- One backup per academic year, archived forever.

## Common failure modes

### "I see only one student after import"

Check the `class_name` in your Excel file vs. what's in `/students/`.
Use the **class filter dropdown** on `/students/` to find them.

### "An import produced wrong scores"

Find the `ImportJob` row on the home dashboard and check the
`validation_issues_json` field. The bug is usually:
- A subject was mis-spelled → see `/settings/subjects/` or correct on the
  review page before confirming
- A grade boundary was wrong → edit `/settings/grade-bands/`
- A student is missing a row → add to the workbook and re-import (it's
  idempotent; existing rows are updated, missing rows are inserted)

### "The logo doesn't show on report cards"

The fixed AUGMAT logo is stored at `media/logos/augmatLogo.png`. Ensure that
file is present in the SchoolDesk installation; it is no longer uploaded
through `/settings/`.

### "Print is blank"

Enable "Background graphics" in the browser print dialog. CSS `color` and
`background` styles don't print by default.

### "I need to bulk-reset all scores for a class"

```bash
python manage.py shell -c "
from results.models import SubjectScore, Student, ImportJob, ValidationIssue
class_name = 'Primary Five'  # change as needed
students = Student.objects.filter(class_name=class_name)
n = SubjectScore.objects.filter(student__in=students).delete()
print('Deleted', n)
"
```

Deleting scores doesn't delete students, so re-import is non-destructive.

## Configuration that the school should review at the start of every year

1. **Motto, address, and LGA** — `/settings/` (school name and logo are fixed)
2. **Term** — set to 1 / 2 / 3 at the start of each term
3. **Academic year** — update to the new `YYYY/YYYY` at the start
4. **Grade bands** — adjust if the school changes its policy
5. **Remark templates** — refresh to current house style

## When to escalate

The software cannot reach out (no internet). Escalation paths:

- **Bugs** — file an issue at the project's repo with a screenshot, the
  file, and the import-job id (visible on the dashboard).
- **Hardware** — local IT (laptop broken, disk full, etc.).
- **Curriculum / policy changes** — school-owner / principal sign-off
  required (this is data, not a software change).

## Security notes

This app has **no authentication** by design (v1.0). The school laptop is
the security boundary. Anyone with physical access to the laptop can read
scores and edit settings.

If the school ever needs to deploy on a shared network, add an
authentication layer (basic-auth reverse proxy, or a future version of
SchoolDesk with username / password) before exposing it.

The `SECRET_KEY` in `settings.py` is a development placeholder. Replace it
in production:

```python
SECRET_KEY = "<long-random-string>"
```

Use `python -c "import secrets; print(secrets.token_urlsafe(64))"` to
generate one.
