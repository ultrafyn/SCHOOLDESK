"""Subject name fuzzy match.

Returns a confidence score for each raw subject name against the
canonical Subject catalog. Decisions per spec DC-10:
    ≥ 0.92  → AUTO_CORRECT
    0.70 – 0.92 → SUGGEST
    < 0.70  → BLOCK

Uses difflib.SequenceMatcher — no native deps, deterministic.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List, Tuple

from results.services.validation.common import Issue, Severity


# Thresholds per spec DC-10
AUTO_THRESHOLD = 0.92
SUGGEST_THRESHOLD = 0.70

# Known Nigerian primary curriculum abbreviations. The fuzzy matcher
# alone misses these because abbreviations have nothing in common with
# their expansion's tokens. When the workbook spells a subject with one
# of these keys (case-insensitive) and the canonical expansion is in the
# catalog, treat it as a confident match.
ABBREVIATIONS = {
    "CCA": "Cultural and Creative Arts",
    "BST": "Basic Science and Technology",
    "PHE": "Physical and Health Education",
    "CRS": "Christian Religious Studies",
    "IRS": "Islamic Religious Studies",
    "NV":  "National Values",
    "PVS": "Prevocational Studies",
    "QRE": "Quantitative Reasoning",
    "CVE": "Civic Education",
    "FRN": "French",
}


def _normalise(s: str) -> str:
    """Lowercase, strip, collapse whitespace, drop punctuation."""
    if not s:
        return ""
    s = s.lower()
    s = "".join(c if c.isalnum() or c.isspace() else " " for c in s)
    return " ".join(s.split())


def _score(a: str, b: str) -> float:
    """Best of multiple similarity metrics.

    Four signals, each designed for a different kind of near-match:
      - SequenceMatcher ratio (handles small typos and word-order swaps)
      - Token-set Jaccard (handles subset overlap without rewarding
        shared single tokens like "science")
      - Token-sorted ratio (same as LCS but on tokens, so word order
        doesn't matter)
      - Token-pair best (handles abbreviations like "Maths" vs
        "Mathematics"; we exclude identical token pairs so a shared
        generic word like "science" doesn't spuriously score 1.0)
      - Substring ratio (handles "PHE" inside "physical and health education")
    """
    if not a or not b:
        return 0.0
    a_tokens = set(a.split())
    b_tokens = set(b.split())

    # SequenceMatcher (LCS) ratio — primary metric.
    lcs = SequenceMatcher(None, a, b).ratio()

    # Token-set Jaccard: intersection over union. Penalises extra tokens
    # in either string so two names that share only a generic word don't
    # spuriously score 1.0.
    jaccard = 0.0
    if a_tokens or b_tokens:
        union = a_tokens | b_tokens
        if union:
            jaccard = len(a_tokens & b_tokens) / len(union)

    # Token-sorted ratio: like LCS but with the words sorted. Catches
    # re-orderings like "Christian Religious Studies" vs "Studies Christian
    # Religious" but without the bonus for shared single tokens.
    token_sorted = SequenceMatcher(None, " ".join(sorted(a_tokens)), " ".join(sorted(b_tokens))).ratio()

    # Token-pair best: abbreviation matcher ("Maths" vs "Mathematics").
    # We skip identical token pairs so a shared generic word like "science"
    # doesn't cause a 1.0 from "basic science" matching "agricultural science".
    # We also require a high threshold (≥0.80) to avoid random character
    # overlap like "maths" vs "arts" (which LCS-rates at 0.67).
    token_best = 0.0
    if a_tokens and b_tokens:
        for ta in a_tokens:
            for tb in b_tokens:
                if ta == tb:
                    continue
                score = SequenceMatcher(None, ta, tb).ratio()
                if score >= 0.80 and score > token_best:
                    token_best = score

    # Substring match — for abbreviations embedded in long names.
    substring = 0.0
    if a in b or b in a:
        substring = min(len(a), len(b)) / max(len(a), len(b))

    return max(lcs, jaccard, token_sorted, token_best, substring)


def match_subjects(raw_subject_names: List[str], catalog_names: List[str]) -> List[Issue]:
    """For each raw subject name, decide AUTO / SUGGEST / BLOCK."""
    norm_catalog = {name: _normalise(name) for name in catalog_names}
    issues: List[Issue] = []

    cache: Dict[str, Issue] = {}
    for raw in raw_subject_names:
        if raw in cache:
            issues.append(cache[raw])
            continue
        issue = _match_one(raw, norm_catalog, catalog_names)
        cache[raw] = issue
        issues.append(issue)

    return issues


def _match_one(raw: str, norm_catalog: Dict[str, str], catalog_names: List[str]) -> Issue:
    if not raw:
        return Issue(
            kind="subject_name",
            severity=Severity.BLOCK,
            raw_value=raw,
            detail="Empty subject name",
        )

    # 1. Check the abbreviation dictionary first. If the workbook uses a
    #    known abbreviation AND the canonical expansion is in the catalog,
    #    auto-correct with full confidence.
    canon = ABBREVIATIONS.get(raw.strip().upper())
    if canon and canon in catalog_names:
        return Issue(
            kind="subject_name",
            severity=Severity.AUTO,
            raw_value=raw,
            suggested_value=canon,
            confidence=1.0,
            detail="Abbreviation match",
        )

    norm_raw = _normalise(raw)

    best_name = ""
    best_score = 0.0
    for cat_name, norm_cat in norm_catalog.items():
        if not norm_cat:
            continue
        score = _score(norm_raw, norm_cat)
        if score > best_score:
            best_score = score
            best_name = cat_name

    if best_score == 1.0:
        return Issue(
            kind="subject_name",
            severity=Severity.AUTO,
            raw_value=raw,
            suggested_value=best_name,
            confidence=1.0,
            detail="Exact match",
        )

    if best_score >= AUTO_THRESHOLD:
        return Issue(
            kind="subject_name",
            severity=Severity.AUTO,
            raw_value=raw,
            suggested_value=best_name,
            confidence=round(best_score, 4),
            detail=f"Auto-corrected (≥{AUTO_THRESHOLD})",
        )

    if best_score >= SUGGEST_THRESHOLD:
        return Issue(
            kind="subject_name",
            severity=Severity.SUGGEST,
            raw_value=raw,
            suggested_value=best_name,
            confidence=round(best_score, 4),
            detail=f"Suggestion ({SUGGEST_THRESHOLD}–{AUTO_THRESHOLD})",
        )

    return Issue(
        kind="subject_name",
        severity=Severity.BLOCK,
        raw_value=raw,
        suggested_value=best_name or "",
        confidence=round(best_score, 4),
        detail=f"No match (<{SUGGEST_THRESHOLD})",
    )
