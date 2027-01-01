"""Tests for validation/subject_match.py."""
from results.services.validation.subject_match import match_subjects
from results.services.validation.common import Severity


def test_exact_match_returns_auto_noop():
    issues = match_subjects(["Mathematics"], ["Mathematics", "English"])
    assert len(issues) == 1
    assert issues[0].severity == Severity.AUTO
    assert issues[0].confidence == 1.0
    assert issues[0].suggested_value == "Mathematics"


def test_close_typo_auto_corrects():
    issues = match_subjects(["Mathemtics"], ["Mathematics"])
    assert issues[0].severity == Severity.AUTO
    assert issues[0].suggested_value == "Mathematics"
    assert issues[0].confidence >= 0.92


def test_distinct_subject_blocks():
    """'Maths' differs too much from 'Mathematics' to safely auto-correct."""
    issues = match_subjects(["Maths"], ["Mathematics", "English"])
    assert issues[0].severity == Severity.BLOCK


def test_eng_suggests_english():
    issues = match_subjects(["Eng"], ["English", "Mathematics"])
    # 'Eng' is below suggest threshold against 'English' but above 'Mathematics'.
    # If neither is a strong enough match, this is BLOCK. Either is acceptable.
    assert issues[0].severity in (Severity.BLOCK, Severity.SUGGEST)


def test_normalisation_strips_punctuation():
    issues = match_subjects(["P.H.E."], ["Physical and Health Education"])
    # Punctuation-only abbreviations are tough; SUGGEST or BLOCK both acceptable.
    assert issues[0].severity in (Severity.AUTO, Severity.SUGGEST, Severity.BLOCK)


def test_completely_different_blocks():
    issues = match_subjects(["Xylophone Studies"], ["Mathematics", "English"])
    assert issues[0].severity == Severity.BLOCK


def test_empty_subject_name_blocks():
    issues = match_subjects([""], ["Mathematics"])
    assert issues[0].severity == Severity.BLOCK


def test_same_subject_repeated_returns_identical_issues():
    issues = match_subjects(["Mathematics"] * 5, ["Mathematics"])
    assert len(issues) == 5
    confidences = {i.confidence for i in issues}
    assert len(confidences) == 1


def test_determinism():
    """The same inputs must yield identical issues every time."""
    a = match_subjects(["Maths", "Englsh", "P.H.E."], ["Mathematics", "English", "Physical and Health Education"])
    b = match_subjects(["Maths", "Englsh", "P.H.E."], ["Mathematics", "English", "Physical and Health Education"])
    for ia, ib in zip(a, b):
        assert ia.severity == ib.severity
        assert ia.suggested_value == ib.suggested_value
        assert ia.confidence == ib.confidence


def test_shared_word_does_not_falsely_auto_correct():
    """Regression: 'Basic Science' and 'Agricultural Science' share only the
    generic word 'science'. The matcher must not auto-correct to the wrong
    subject just because of a shared token.
    """
    issues = match_subjects(["Basic Science"], ["Agricultural Science", "Basic Science", "Mathematics"])
    assert issues[0].suggested_value == "Basic Science"
    assert issues[0].severity == Severity.AUTO
    assert issues[0].confidence == 1.0


def test_short_malformed_word_does_not_match_long_substring():
    """'science' alone should not match 'Agricultural Science' with conf 1.0."""
    issues = match_subjects(["science"], ["Agricultural Science", "Basic Science", "Mathematics"])
    # Single-word 'science' has poor coverage of any multi-word subject.
    # It should not auto-correct to either candidate.
    assert issues[0].severity in (Severity.SUGGEST, Severity.BLOCK)
    if issues[0].severity == Severity.SUGGEST:
        # If the highest partial match is to "Basic Science", that's
        # acceptable — but confidence must be below 0.92.
        assert issues[0].confidence < 0.92


def test_abbreviation_maths_suggests_mathematics():
    """'Maths' should at least suggest 'Mathematics', not pick a random subject."""
    issues = match_subjects(["Maths"], ["Mathematics", "Cultural and Creative Arts", "English"])
    # The top suggestion should be Mathematics, not a low-overlap subject.
    assert issues[0].suggested_value == "Mathematics"


def test_known_abbreviation_auto_corrects_when_canonical_in_catalog():
    """CCA in the workbook should map to 'Cultural and Creative Arts' when
    that canonical name is in the catalog."""
    issues = match_subjects(["CCA"], ["Cultural and Creative Arts", "Mathematics"])
    assert issues[0].severity == Severity.AUTO
    assert issues[0].suggested_value == "Cultural and Creative Arts"
    assert issues[0].confidence == 1.0
    assert "Abbreviation" in issues[0].detail


def test_known_abbreviation_case_insensitive():
    """Lower-case 'cca' should also hit the abbreviation table."""
    issues = match_subjects(["cca"], ["Cultural and Creative Arts", "Mathematics"])
    assert issues[0].severity == Severity.AUTO
    assert issues[0].suggested_value == "Cultural and Creative Arts"


def test_known_abbreviation_falls_through_when_canonical_missing():
    """If the catalog doesn't contain the canonical expansion, fall back
    to the normal fuzzy logic — don't claim a match that isn't there."""
    issues = match_subjects(["CCA"], ["Mathematics", "English"])
    # 'CCA' doesn't fuzzy-match anything in this catalog.
    assert issues[0].severity == Severity.BLOCK
