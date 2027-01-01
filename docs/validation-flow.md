# Validation Flow

The validation pipeline runs three independent checks on a parsed file and
hands a single `ValidationResult` dataclass to the upload review view. The
view renders three tables — one per severity bucket — and posts back the
user's decisions to the importer.

## Architecture

```
            ┌─────────────────────┐
            │     ParsedFile      │
            └──────────┬──────────┘
                       │
            ┌──────────▼──────────┐
            │  orchestrator.run() │
            └──────────┬──────────┘
                       │
        ┌──────────────┼──────────────────┐
        │              │                  │
   subject_match   duplicate_check    range_check
        │              │                  │
        └──────────────┼──────────────────┘
                       │
            ┌──────────▼──────────┐
            │  ValidationResult   │
            │  ├─ auto_fixes      │
            │  ├─ suggestions     │
            │  └─ blocks          │
            └──────────┬──────────┘
                       │
            ┌──────────▼──────────┐
            │   /upload/review/   │  ←  rendered as 3 tables
            └──────────┬──────────┘
                       │  user checks / edits / clicks Accept All
                       ▼
            ┌─────────────────────┐
            │  /upload/confirm/   │  ←  bulk_importer runs atomic
            └─────────────────────┘
```

## Severity buckets

| Severity | Threshold (subject match) | What the UI shows | User action |
|---|---|---|---|
| `AUTO`   | ≥ 0.92 confidence       | "Auto-corrected: P H E → Physical and Health Education" | None required; checkbox to undo per row, plus global "Undo all auto" |
| `SUGGEST` | 0.70 – 0.92 confidence | "Suggested: Maths → Mathematics (0.625)" | Approve / reject / edit per row, plus "Approve all" |
| `BLOCK`  | < 0.70                  | "Unknown subject: Xylophone Studies" | Must add to Subject Catalog (C4) or skip the row |

Duplicates are always `SUGGEST`. Range-check issues are always `BLOCK`.

## Subject match — how the score is computed

We use three signals and take the max:

1. **`SequenceMatcher.ratio()`** (LCS) — the standard difflib score.
2. **Token-pair best** — the best LCS ratio of any individual token pair.
   Catches abbreviations like "Maths" → "Mathematics" (only when the
   underlying letters match enough).
3. **Substring ratio** — one string being contained in the other, scaled
   by length.

This combines a forgiving LCS for typos with a tight substring check for
literal inclusions. Punctuation is dropped before comparison.

## Duplicate check — how

Within a single `ParsedRow` (one class / one sheet), we iterate students
in order. For each, we keep a `dict[normalised_name, first_row_index]`.
Each new name either matches an entry exactly (SUGGEST, confidence 1.0)
or fuzzy-matches one entry above 0.85 (SUGGEST, confidence = score).
We do **not** pair students pairwise — O(n²) is wasteful for 50-student
classes, and the first-match heuristic is sufficient.

## Range check — how

The parser already enforces the per-cell bounds (CW 0–10, HW 0–10, FA 0–5,
SA 0–5, EX 0–70). The validator's range check is **belt-and-braces**:
after the parser returns the parsed data, we re-check the in-memory
shape. Specifically:

- `classwork` ∈ [0, 10]
- `homework` ∈ [0, 10]
- `first_assessment` ∈ [0, 5]
- `second_assessment` ∈ [0, 5]
- `exam_score` ∈ [0, 70]
- `classwork + homework + first_assessment + second_assessment + exam_score` ≤ 100

If any check fails, the issue is BLOCK. We expect this to fire only when
a future parser variant relaxes, or when a non-Excel input slips through.

## Determinism

`subject_match` uses `SequenceMatcher(None, a, b)` which is deterministic.
`duplicate_check` is order-dependent (first match wins) but for any
permutation of the input that doesn't change relative order, the output is
identical. `range_check` is order-independent. Across runs with the same
input, the orchestrator produces identical issues.

## Auditability

Every issue carries `kind`, `severity`, `raw_value`, `suggested_value`,
`confidence`, `sheet`, and `row_index`. The importer persists these into
`ValidationIssue` rows. If the user later disputes a decision, the
audit trail shows what was suggested and what they chose.

## How the UI consumes `ValidationResult`

```python
context = {
    "auto_fixes": [i.to_dict() for i in result.auto_fixes],
    "suggestions": [i.to_dict() for i in result.suggestions],
    "blocks": [i.to_dict() for i in result.blocks],
    "can_proceed": not result.has_blocks,
}
```

Three tables in the HTML; one submit button per table; a single "Confirm
Import" button at the bottom. The view POSTs to `/upload/confirm/` with
the user's decisions; the importer resolves the data and writes to the DB.