# Excel Format Specification (LOCKED)

This is the **pixel-perfect** specification of the two Excel formats that
SchoolDesk must accept. Any deviation between a real-world file and what is
described here is a **bug to report**, not a reason to change the spec.

One sample file ships in the repo:

- `samples/PRIMARY 5.xlsx` — 7-sheet Format A workbook (one sheet per subject).

---

## Format A — CA workbook (form-master style)

**One subject per sheet, one or more sheets per workbook.** A single-sheet
workbook is one subject for one class (the form master's submission). A
multi-sheet workbook is one consolidated submission from the exam officer
containing every subject for one class, one sheet per subject.

### Layout

```
Row 1:  [merged A1:L1] School name (string, free text, may include trailing punctuation).
Row 2:  [merged A2:L2] "CONTINOUS ASSESSMENT SCORE SHEET." (or similar).
Row 3:  [merged A3:C3] "SUBJECT:  <Name>"  e.g. "SUBJECT:  P H E "
        [merged D3:F3] "CLASS: <ClassName>"
        [merged G3:I3] "TERM: <Term>"
        [J3]                          "SESSION: <YYYY/YYYY>"
Row 4:  A= S/NO  B= NAME OF STUDENT  C= CLASS WORK 5MARKS  D= HOME WORK 5MARKS
        E= FIRST ASSESSMENT 10 MARKS  F= SECOND ASSESSMENT 10 MARK
        G= CA / TOTAL 30 MARKS  H= EXAM 70MARKS  I= GRAND TOTAL 100 MARKS
        J= SUBJECT POSITION  K= GRADE  L= REMARK
Row 5+: A= integer serial  B= student name (string)
        C= class work   (0–5)
        D= home work    (0–5)
        E= 1st assess.  (0–10)
        F= 2nd assess.  (0–10)
        G= formula =C+D+E+F  (CA total, 0–30)
        H= exam         (0–70)
        I= formula =G+H  (grand total, 0–100)
        J= formula =RANK(I, $I$5:$I$49)
        K= formula grade letters
        L= formula grade remarks
```

### Header detection rules (used by format auto-detector)

A workbook is **Format A** if **all** of the following hold:

1. First non-empty row contains the literal "SUBJECT" or "ASSESSMENT" or "ASSESSMENT SCORE".
2. Row 4 contains "NAME OF STUDENT" in column B.
3. Row 4 contains "CLASS WORK" or "HOME WORK" in C/D.
4. Row 4 contains "EXAM" in column H.

### Subject extraction

- Subject name: text after `SUBJECT:` in `A3` (or the merged range `A3:C3`).
  Whitespace-normalised, doubled-up internal spaces collapsed.
- Class name: text after `CLASS:` in `D3` (or merged `D3:F3`).
- Term: text after `TERM:` in `G3` (or merged `G3:I3`).
- Session / academic year: text after `SESSION:` in `J3`. Must match `\d{4}/\d{4}`.

### Score extraction per row

| Column | Component | Max (workbook) | Max (model) | Maps to |
|---|---|---|---|---|
| C | Class work      | 5  | 10 | `classwork` |
| D | Home work       | 5  | 10 | `homework` |
| E | 1st assessment  | 10 | 5  | `first_assessment` |
| F | 2nd assessment  | 10 | 5  | `second_assessment` |
| H | Exam            | 70 | 70 | `exam_score` |
| G | =C+D+E+F        | —  | —  | ignored (computed at import time) |
| I | =G+H            | —  | —  | ignored |

The workbook's per-cell caps differ from the model's per-field caps on
purpose: the workbook says "5 MARKS" for Class Work / Home Work and "10
MARKS" for the two assessments; the AUGMAT report card displays the same
four components against caps of 10 / 10 / 5 / 5. The model is intentionally
tolerant — it accepts any workbook value up to its own cap, so the workbook
stays unchanged while the form master can enter 5/5 (workbook max) and the
model field happily stores it (since 5 ≤ 10).

The four components sum to 30 (CA total); the model never folds or
combines them. (See DC-1.)

The workbook's per-cell caps (5/5/10/10) are the binding constraint on
import — the parser rejects a classwork of 6 with a `ParseError`. The
model's per-field caps (10/10/5/5) are wider so any workbook value in
the overlapping range 0–5 always stores cleanly. The two layouts
overlap on the value range 0–5 to keep the form master's muscle memory
intact.

### Empty cells / formulas

- Empty C, D, E, F, H → 0.
- A cell that is a formula referencing other cells → accept the formula's
  evaluated value (openpyxl `data_only=False` yields the formula; we
  detect formulas and use the underlying value if available, otherwise 0).
- A cell containing a text string in a score column → REJECT with pointer
  `(row, column)`.

### What we ignore

- Columns J, K, L (position, grade, remark) — the school has formulas, we
  compute them ourselves.
- The merged-cell header decoration.

### What we MUST NOT do

- Re-order columns.
- Assume fixed row count. The school may put 25 rows (sample) or 60.
- Reject a workbook that has extra blank rows below the last student.

---

## Common parsing rules (Format A)

### Data types we accept in-score

- Integer (5, 10, 70) ✓
- Float (7.5, 8.25) ✓ → rounded to 2dp.
- Formula evaluating to a number ✓ → use formula value.
- Blank / empty ✓ → 0.
- Text ✗ → REJECT with `(row, column, "Expected number, got 'John'")`.
- Negative numbers ✗ → REJECT.
- Numbers > max for the column ✗ → REJECT.

### Student name handling

- Names in column B may be `"SMITH JOHN"` (uppercase) or `"Smith, John"`.
- Normalise: trim, collapse whitespace, title-case the rest.
- `first_name`, `last_name`, `middle_name` are **derived** at import time
  using the school's existing convention. v1.0 rule: take the last word
  as `last_name`, the rest as `first_name + middle_name`.

### Per-row tolerance

- A row with **no score at all** (all blanks) is silently skipped.
- A row with **only a serial** and blank name and blank scores → silently skipped.
- A row with **a name but no scores** → kept as a student row with zero
  scores (likely the form master has not entered yet; the report card will
  show "0" for that subject).

### Atomicity

Whatever the parser produces, the **importer** treats a single file as one
unit. Either the whole file imports or nothing imports.

---

## Sample files in `samples/`

- `samples/PRIMARY 5.xlsx` — 7-sheet Format A workbook, one subject per
  sheet, 24 students, class "Primary Five", session 2024/2025.

The dev workflow will use this file for everything.

---

## Future formats (NOT v1.0)

- Format C — CSV with a header row of `admission_no,subject,ca1,ca2,ca3,exam`.
  Trivial to add in v1.1 if a school asks. **Out of scope for v1.0.**
