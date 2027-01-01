# Parser Contract (v1.1)

This is the in-memory shape that downstream code (validation + import) can
rely on. The parsers' only job is to produce this shape — they know nothing
about Django, the ORM, or the report card.

## Public API

```python
from results.services.parsers import (
    detect, parse, ParseError, ParsedFile, ParsedRow, StudentScores, ScoreCell,
)

# Returns "a" or "b".
fmt: str = detect(path_to_xlsx)

# Returns a ParsedFile. `force_format` overrides detection.
result: ParsedFile = parse(path_to_xlsx, force_format="a", term="1", academic_year="2024/2025")
```

## Type definitions

```python
ScoreCell = Tuple[float, float, float, float, float]
#           ^classwork ^homework ^first_assessment ^second_assessment ^exam_score

SubjectScoreMap = Dict[str, ScoreCell]
# subject name -> score cell

@dataclass
class StudentScores:
    student_name: str                       # raw, untrimmed to the inside only
    scores: SubjectScoreMap                 # may be empty if no subject found

@dataclass
class ParsedRow:
    class_name: str                         # may be empty if not in workbook; the
                                            # upload form's class dropdown overrides
                                            # this on import (see DC-9).
    students: List[StudentScores]
    term: Optional[str]                     # "1" / "2" / "3" or None
    academic_year: Optional[str]            # "YYYY/YYYY" or None
    source: str                             # "a" or "b"
    sheet: str                              # workbook sheet name
    raw_filename: str                       # basename of source file

@dataclass
class ParsedFile:
    rows: List[ParsedRow]                   # Format A: 1 row per sheet in the workbook
    raw_filename: str
    errors: List[ParseError]                # per-cell errors that didn't abort the file

class ParseError(Exception):
    row: int                                # 1-indexed; 0 = file-level
    column: int                             # 1-indexed; 0 = row-level
    message: str
```

## Invariants (parsers MUST uphold)

1. **A `ParsedFile` is never partially constructed.** Either parsing succeeds
   and all rows are populated, or the function returns a `ParsedFile` with
   whatever could be salvaged and `errors` filled in. **No unhandled
   exceptions leak to the caller.**
2. **A bad cell drops the row, not the file.** Format A drops the entire
   student row when any of (cw, hw, a1, a2, exam) is bad. A bad sheet
   (missing SUBJECT: header) still produces a row but with no scores —
   validation will flag it.
3. **Subject names are **strings as written in the workbook**.** Whitespace
   is trimmed; internal doubled-up spaces are collapsed (Format A's
   "P H E" stays as-is because the workbook explicitly writes double
   spaces; downstream validation will fuzzy-match it against
   "Physical and Health Education").
4. **A row with no name AND no serial is silently skipped.** A row with a
   serial but no name is silently skipped. A row with a name but no scores
   is **kept** (with empty `scores`) so the importer can create the Student
   row even before the form master finishes data entry.
5. **Format A's four rubric components are stored separately.** Each of
   `classwork`, `homework`, `first_assessment`, `second_assessment` is
   stored as the form master entered it. There is no folding or
   combining — the model stores four fields with caps (10, 10, 5, 5).
6. **Format B's single CA is split proportionally.** Format B's workbook
   has only a single 0–30 CA cell. The parser splits it across the four
   rubric components using `_split_ca` (each component gets its share of
   the original total, clipped to that component's cap). Sum equals the
   original CA within ±0.04 rounding.
7. **`term` and `academic_year` may be empty strings.** The caller (upload
   view) is responsible for filling them from the form before passing the
   `ParsedFile` to validation.

## What the parsers DO NOT do

- Do not call the ORM. The parser returns pure data.
- Do not raise on bad cells — they go in `errors` instead.
- Do not deduplicate students. (That's the validation pipeline's job.)
- Do not run validation. (Same.)
- Do not write to disk.

## Errors format

Every cell-level error is a `ParseError(row, column, message)`. The
upload view surfaces these in a red banner.

Examples:

- `ParseError(row=5, column=8, message="Exam out of range [0, 70], got 80")`
- `ParseError(row=7, column=4, message="Home Work expected number, got text 'N/A'")`
- `ParseError(row=2, column=0, message="No subject blocks found in sheet 'Sheet1'")`

## Idempotency

- The parsers are stateless. Calling `parse()` twice on the same file
  produces identical `ParsedFile` objects (except for `errors` ordering,
  which is insertion order — stable).
- The parsers do **not** read `score_count`, `student_count`, or any
  counter from the workbook. They count their own rows.

## Testing fixtures

Build xlsx files in-test using `results.tests.fixtures_builders.write_format_a`
and `write_format_a`. We do not commit binary fixtures — keep the repo
text-only.
