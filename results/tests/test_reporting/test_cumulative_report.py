"""Cumulative (year-end) report card — averages across available terms."""
import pytest
from decimal import Decimal

from results.models import GradeBand
from results.services.reporting.report_card import build_cumulative_report
from results.tests.factories import make_score, make_school, make_student, make_subject


@pytest.fixture
def cumulative_db(db):
    school = make_school(term="1", academic_year="2024/2025")
    GradeBand.objects.create(letter="A", min_score=70, max_score=100, remark="EXCELLENT", position_in_ranking=1)
    GradeBand.objects.create(letter="B", min_score=60, max_score=69, remark="V.GOOD", position_in_ranking=2)
    math = make_subject("Mathematics", section="core", code="MTH")
    ada = make_student("Ada", "Lovelace", class_name="PRIMARY FIVE", admission_no="CUM-001")
    bab = make_student("Bab", "Babbage", class_name="PRIMARY FIVE", admission_no="CUM-002")
    # Ada: three terms of total 94 → average 94 → grade A.
    for term in ("1", "2", "3"):
        make_score(ada, math, term=term, classwork=8, homework=8,
                   first_assessment=4, second_assessment=4, exam_score=70)
    # Bab: term1 80, term2 60, term3 40 → avg 60 → grade B.
    make_score(bab, math, term="1", classwork=7, homework=7,
               first_assessment=3, second_assessment=3, exam_score=60)
    make_score(bab, math, term="2", classwork=5, homework=5,
               first_assessment=3, second_assessment=3, exam_score=44)
    make_score(bab, math, term="3", classwork=3, homework=3,
               first_assessment=2, second_assessment=2, exam_score=30)
    return {"school": school, "math": math, "ada": ada, "bab": bab}


@pytest.mark.django_db
def test_cumulative_averages_across_three_terms(cumulative_db):
    report = build_cumulative_report(cumulative_db["ada"], academic_year="2024/2025")
    assert report["term"] == "Cumulative"
    assert len(report["subjects"]) == 1
    s = report["subjects"][0]
    assert s["term1_total"] == 94
    assert s["term2_total"] == 94
    assert s["term3_total"] == 94
    assert s["yearly_total"] == 282
    assert s["grade"] == "A"
    # Footer average uses fixed ÷ 27 (9 subjects × 3 terms), not subject count.
    assert report["average"] == round(282 / 27, 2)


@pytest.mark.django_db
def test_cumulative_report_includes_term_and_yearly_totals(cumulative_db):
    report = build_cumulative_report(cumulative_db["ada"], academic_year="2024/2025")
    s = report["subjects"][0]
    assert s["term1_total"] == 94
    assert s["term2_total"] == 94
    assert s["term3_total"] == 94
    assert s["yearly_total"] == 282


@pytest.mark.django_db
def test_cumulative_position_uses_averaged_totals(cumulative_db):
    report = build_cumulative_report(cumulative_db["ada"], academic_year="2024/2025")
    # Ada avg 94 > Bab avg 60 → Ada first.
    assert report["position_in_class"] == 1


@pytest.mark.django_db
def test_cumulative_grades_differ_from_per_term(cumulative_db):
    """Bab's term 1 was grade A (80). Cumulative is grade B (avg 60)."""
    report = build_cumulative_report(cumulative_db["bab"], academic_year="2024/2025")
    assert report["subjects"][0]["grade"] == "B"
    assert abs(report["subjects"][0]["total"] - 60) < 0.05


@pytest.mark.django_db
def test_cumulative_uses_available_terms_when_one_missing(cumulative_db):
    """Student has only term 1 + 2 — footer average divides by 18."""
    cur = make_student("Cur", "Curie", class_name="PRIMARY FIVE", admission_no="CUM-003")
    make_score(cur, cumulative_db["math"], term="1", classwork=8, homework=8,
               first_assessment=4, second_assessment=4, exam_score=70)
    make_score(cur, cumulative_db["math"], term="2", classwork=8, homework=8,
               first_assessment=4, second_assessment=4, exam_score=70)
    report = build_cumulative_report(cur, academic_year="2024/2025")
    assert len(report["subjects"]) == 1
    assert report["subjects"][0]["total"] == 94
    assert report["average"] == round(188 / 18, 2)


@pytest.mark.django_db
def test_cumulative_empty_when_no_scores_in_any_term(db):
    stu = make_student("Empty", "Case", class_name="PRIMARY FIVE", admission_no="CUM-EMPTY")
    report = build_cumulative_report(stu, academic_year="2024/2025")
    assert report["term"] == "Cumulative"
    assert report["subjects"] == []
    assert report["total"] == 0


@pytest.mark.django_db
def test_cumulative_footer_average_divides_by_27_for_three_terms(cumulative_db):
    """Real-world example: total marks ÷ 27 when all three terms are present."""
    ada = cumulative_db["ada"]
    yearly_totals = [262, 184, 90, 192, 208, 256, 298, 271, 294, 277]
    subjects = [
        make_subject(f"Subject {i}", section="core", code=f"S{i:02d}")
        for i in range(1, len(yearly_totals))
    ]
    for subj, yearly in zip(subjects, yearly_totals[1:], strict=True):
        # Split yearly total evenly across three terms for seeding.
        per_term = yearly / 3
        cw = hw = fa = sa = per_term / 4
        exam = 0
        for term in ("1", "2", "3"):
            make_score(ada, subj, term=term, classwork=cw, homework=hw,
                       first_assessment=fa, second_assessment=sa, exam_score=exam)
    # First subject uses fixture math (282); others sum to 2332 - 262 = 2070... 
    # Simpler: assert the formula directly on a known total.
    report = build_cumulative_report(ada, academic_year="2024/2025")
    assert report["average"] == round(report["total"] / 27, 2)


@pytest.mark.django_db
def test_cumulative_example_total_2332_divided_by_27(cumulative_db):
    """Footer average for 2332 total marks with three terms = 86.37."""
    ada = cumulative_db["ada"]
    yearly_by_subject = [262, 184, 90, 192, 208, 256, 298, 271, 294, 277]
    subject_names = [
        "Christian Religious Studies",
        "Cultural and Creative Art",
        "Cultural and Creative Arts",
        "Handwriting",
        "Language Art",
        "Number Concept",
        "Physical Education",
        "Pre-science",
        "Social Skills",
        "Songs/Rhymes",
    ]
    from results.models import SubjectScore
    SubjectScore.objects.filter(student=ada, academic_year="2024/2025").delete()
    for name, yearly in zip(subject_names, yearly_by_subject, strict=True):
        subj = make_subject(name, section="core", code=name[:8].upper())
        # Store the per-term total in `exam_score` (CA components at 0).
        # Per-term values are quantised to 2dp (model field constraint).
        # Per-term totals that don't divide by 3 lose 0.01 per term; the
        # 3×0.01 drift across the 3 affected subjects is +0.03 vs the
        # textbook 2332 sum. The footer-average formula (total ÷ 27) still
        # rounds to the user-expected 86.37.
        per_term = round(yearly / 3, 2)
        for term in ("1", "2", "3"):
            make_score(ada, subj, term=term,
                       classwork="0", homework="0",
                       first_assessment="0", second_assessment="0",
                       exam_score=str(per_term))
    report = build_cumulative_report(ada, academic_year="2024/2025")
    # 7 subjects with per_term = yearly / 3 store exactly yearly; 3 subjects
    # (208, 271, 277) lose 0.01 per term × 3 terms = 0.09 each… actually the
    # 2dp quantise keeps the str value, so only subjects whose rounded
    # per_term has a non-zero fractional part contribute drift. Assert with
    # tolerance.
    assert abs(report["total"] - 2332) < 0.1
    assert report["average"] == 86.37


@pytest.mark.django_db
def test_cumulative_ignores_other_academic_years(cumulative_db):
    """Scores in a different year must not feed into this year's cumulative."""
    make_score(cumulative_db["ada"], cumulative_db["math"],
               term="1", academic_year="2099/2100",
               classwork=10, homework=10, first_assessment=5, second_assessment=5,
               exam_score=70)
    report = build_cumulative_report(cumulative_db["ada"], academic_year="2024/2025")
    # The 2099/2100 row does not pollute the 2024/2025 cumulative average.
    assert report["subjects"][0]["total"] == 94
