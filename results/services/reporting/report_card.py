"""Compute report-card data for a single student in a given (term, year).

Returns a dict ready for the template:

    {
        "student": <Student>,
        "term": "1",
        "academic_year": "2024/2025",
        "subjects": [
            {
                "subject_name": "Mathematics",
                "section": "core",
                "classwork": 8, "homework": 7, "first_assessment": 4, "second_assessment": 3,
                "exam": 60, "total": 82, "total_ca": 22,
                "grade": "A",
                "remark": "EXCELLENT",
                "position_in_class": 3,
                "class_highest": 92,
                "class_lowest": 31,
                "class_average": 58.4,
                "mid_term_drills_obtainable": 30,
                "exams_obtainable": 70,
            },
            …
        ],
        "total": 567,
        "average": 70.875,
        "max_total": 700,           # 100 * len(subjects)
        "position_in_class": 5,
        "form_master_remark": "Very good result — well done.",
        "principal_remark": "A very good performance — congratulations.",
        "class_size": 24,
        "term_ending_date": date,
        "next_term_begins": date,
        "average_age_of_class": 10.5,
        "no_of_pupils_in_class": 24,
    }

Per-student overrides from `ReportCardAdjustment` are applied where
present; otherwise values are auto-computed (GradeBand lookup and
competition rank).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from django.db.models import Avg

from results.constants import CUMULATIVE_SUBJECT_COUNT
from results.models import (
    GradeBand,
    RemarkTemplate,
    ReportCardAdjustment,
    School,
    Student,
    SubjectOrder,
    SubjectScore,
)


# School-wide per-term header information. Each card shows 100 marks (30 +
# 70) so the report's "OUT OF" denominator is dynamic per subject count.
MID_TERM_DRILLS_OBTAINABLE = 30
EXAMS_OBTAINABLE = 70


def _format_number(value):
    """Return int if value is a whole number, otherwise keep as float."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


@dataclass
class SubjectReportRow:
    subject_name: str
    section: str
    classwork: float
    homework: float
    first_assessment: float
    second_assessment: float
    exam: float
    mid_term_drills_obtainable: int
    exams_obtainable: int
    total: float
    grade: str
    remark: str
    position_in_class: int
    class_highest: float
    class_lowest: float
    class_average: float


def build_report(
    student: Student,
    *,
    term: str,
    academic_year: str,
) -> Dict:
    """Build a report for the given (term, academic_year)."""
    scores = list(
        SubjectScore.objects.filter(
            student=student, term=term, academic_year=academic_year
        ).select_related("subject")
    )
    classmates = Student.objects.filter(class_name=student.class_name)
    classmate_scores = list(
        SubjectScore.objects.filter(
            student__in=classmates, term=term, academic_year=academic_year
        )
    )
    return _build_report_dict(
        student, term=term, academic_year=academic_year,
        scores=scores, classmate_scores=classmate_scores,
        classmates=classmates, apply_adjustments=True,
    )


def build_cumulative_report(
    student: Student,
    *,
    academic_year: str,
) -> Dict:
    """Build a cumulative report with term totals and a yearly total."""
    raw = list(
        SubjectScore.objects.filter(
            student=student, term__in=["1", "2", "3"],
            academic_year=academic_year,
        ).select_related("subject")
    )
    if not raw:
        report = _empty_report(student, "Cumulative", academic_year)
        _attach_header_meta(report, student)
        return report

    subject_totals = _aggregate_cumulative_subject_totals(raw)
    classmates = Student.objects.filter(class_name=student.class_name)
    classmate_raw = list(
        SubjectScore.objects.filter(
            student__in=classmates, term__in=["1", "2", "3"],
            academic_year=academic_year,
        ).select_related("subject")
    )
    classmate_totals = _aggregate_cumulative_subject_totals(classmate_raw, by_student=True)

    return _build_cumulative_report_dict(
        student,
        term="Cumulative",
        academic_year=academic_year,
        subject_totals=subject_totals,
        classmate_totals=classmate_totals,
        classmates=classmates,
    )


def _aggregate_cumulative_subject_totals(rows, *, by_student: bool = False):
    """Aggregate term totals by subject or by (student, subject)."""
    out = {}
    for r in rows:
        key = (r.student_id, r.subject_id) if by_student else r.subject_id
        entry = out.setdefault(
            key,
            {
                "student_id": r.student_id,
                "subject": r.subject,
                "term_totals": {
                    "1": Decimal("0.00"),
                    "2": Decimal("0.00"),
                    "3": Decimal("0.00"),
                },
                "terms_present": set(),
            },
        )
        total = _total(r)
        entry["term_totals"][r.term] += total
        entry["terms_present"].add(r.term)
    return out


def _build_cumulative_report_dict(
    student: Student,
    *,
    term: str,
    academic_year: str,
    subject_totals: dict,
    classmate_totals: dict,
    classmates,
) -> Dict:
    subject_rows = []
    totals = []
    averages = []

    for entry in subject_totals.values():
        term_totals = entry["term_totals"]
        present = entry["terms_present"]
        yearly_total = float(sum(term_totals.values()))
        term_count = len(present) if present else 1
        average = round(yearly_total / term_count, 2)
        grade, remark = _grade(average)
        position = _position_in_subject_among_classmates(
            student.id, entry["subject"].id, average, classmate_totals
        )

        subject_rows.append({
            "subject_name": entry["subject"].name,
            "section": entry["subject"].section,
            "term1_total": _format_number(float(term_totals["1"])),
            "term2_total": _format_number(float(term_totals["2"])),
            "term3_total": _format_number(float(term_totals["3"])),
            "yearly_total": _format_number(yearly_total),
            "total": _format_number(average),
            "average": _format_number(average),
            "grade": grade,
            "remark": remark,
            "position_in_class": position,
        })
        totals.append(yearly_total)
        averages.append(average)

    overall_total = sum(totals)
    subject_count = len(subject_rows)
    student_terms: set = set()
    for entry in subject_totals.values():
        student_terms |= entry["terms_present"]
    term_count = len(student_terms) if student_terms else 1
    # Footer average: total marks ÷ fixed curriculum slots (9 × terms present).
    # 1 term → ÷ 9, 2 terms → ÷ 18, 3 terms → ÷ 27.
    divisor = CUMULATIVE_SUBJECT_COUNT * term_count
    overall_average = round(overall_total / divisor, 2) if divisor else 0
    max_total = 300 * subject_count
    overall_position = _overall_position_in_class_from_cumulative(classmate_totals, overall_total)

    report = {
        "student": student,
        "term": term,
        "academic_year": academic_year,
        "subjects": subject_rows,
        "total": _format_number(overall_total),
        "max_total": _format_number(max_total),
        "average": _format_number(overall_average),
        "position_in_class": overall_position,
        "form_master_remark": _pick_remark(overall_average, "form_master"),
        "principal_remark": _pick_remark(overall_average, "principal"),
        "class_size": classmates.count(),
    }
    _attach_header_meta(report, student)
    return report


def _position_in_subject_among_classmates(student_id, subject_id, target_avg, classmate_totals):
    totals = []
    for (stu_id, subj_id), entry in classmate_totals.items():
        if subj_id != subject_id:
            continue
        present = entry["terms_present"]
        yearly_total = float(sum(entry["term_totals"].values()))
        avg = float(yearly_total) / len(present) if present else 0
        totals.append(avg)

    totals.sort(reverse=True)
    position = 1
    last = None
    for idx, value in enumerate(totals, start=1):
        if last is None or value != last:
            position = idx
            last = value
        if value == target_avg:
            return position
    return position


def _overall_position_in_class_from_cumulative(classmate_totals, target_total):
    student_totals = {}
    for (student_id, _), entry in classmate_totals.items():
        student_totals[student_id] = student_totals.get(student_id, 0.0) + float(sum(entry["term_totals"].values()))
    totals_sorted = sorted(student_totals.values(), reverse=True)
    position = 1
    last = None
    for idx, total in enumerate(totals_sorted, start=1):
        if last is None or total != last:
            position = idx
            last = total
        if total == target_total:
            return position
    return position


def _average_rows_by_subject(
    rows: List[SubjectScore],
    *,
    term_label: str,
    academic_year: str,
) -> List[SubjectScore]:
    """Group by subject, average each per-component cell across the rows."""
    by_subj: Dict[int, List[SubjectScore]] = {}
    for r in rows:
        by_subj.setdefault(r.subject_id, []).append(r)
    ghosts: List[SubjectScore] = []
    for subj_id, group in by_subj.items():
        n = len(group)
        ghosts.append(SubjectScore(
            student=group[0].student, subject=group[0].subject,
            term=term_label, academic_year=academic_year,
            classwork=_avg([r.classwork for r in group]),
            homework=_avg([r.homework for r in group]),
            first_assessment=_avg([r.first_assessment for r in group]),
            second_assessment=_avg([r.second_assessment for r in group]),
            exam_score=_avg([r.exam_score for r in group]),
        ))
    return ghosts


def _average_rows_by_student_subject(
    rows: List[SubjectScore],
    *,
    term_label: str,
    academic_year: str,
) -> List[SubjectScore]:
    """Group by (student_id, subject_id), average each per-component cell."""
    by_key: Dict[Tuple[int, int], List[SubjectScore]] = {}
    for r in rows:
        by_key.setdefault((r.student_id, r.subject_id), []).append(r)
    ghosts: List[SubjectScore] = []
    for (student_id, subj_id), group in by_key.items():
        n = len(group)
        ghosts.append(SubjectScore(
            student_id=student_id, subject_id=subj_id,
            term=term_label, academic_year=academic_year,
            classwork=_avg([r.classwork for r in group]),
            homework=_avg([r.homework for r in group]),
            first_assessment=_avg([r.first_assessment for r in group]),
            second_assessment=_avg([r.second_assessment for r in group]),
            exam_score=_avg([r.exam_score for r in group]),
        ))
    return ghosts


def _avg(values) -> Decimal:
    """Average a list of Decimals (or Nones), returning a 2dp Decimal."""
    nums = [float(v) for v in values if v is not None]
    if not nums:
        return Decimal("0.00")
    return Decimal(sum(nums) / len(nums)).quantize(Decimal("0.01"))


def _build_report_dict(
    student: Student,
    *,
    term: str,
    academic_year: str,
    scores: List[SubjectScore],
    classmate_scores: List[SubjectScore],
    classmates,
    apply_adjustments: bool = True,
) -> Dict:
    """Build the report dict from already-loaded score rows.

    `term` is the label rendered in the header ("1"/"2"/"3" or "Cumulative").
    When `apply_adjustments` is False, `ReportCardAdjustment` rows are
    ignored (cumulative view).
    """
    if not scores:
        report = _empty_report(student, term, academic_year)
        _attach_header_meta(report, student)
        return report

    # Index classmate scores by subject for O(1) per-subject lookups.
    by_subj: Dict[int, List[SubjectScore]] = {}
    for cs in classmate_scores:
        by_subj.setdefault(cs.subject_id, []).append(cs)

    # Adjustments only apply to per-term views.
    adj_map = (
        _adjustments_map(student, term, academic_year)
        if apply_adjustments else {}
    )

    subject_rows: List[SubjectReportRow] = []
    totals: List[float] = []
    for score in scores:
        subj = score.subject
        per_subject_list = by_subj.get(subj.id, [])
        if per_subject_list:
            totals_list = [float(_total(s)) for s in per_subject_list]
            highest = max(totals_list)
            lowest = min(totals_list)
            average = round(sum(totals_list) / len(totals_list), 2)
        else:
            highest = lowest = average = 0.0

        auto_position = _position_in_class(per_subject_list, score)
        position = int(adj_map.get((subj.id, "position")) or auto_position)

        total = float(_total(score))
        auto_grade, auto_remark = _grade(total)
        grade = adj_map.get((subj.id, "grade")) or auto_grade
        remark = auto_remark

        subject_rows.append(SubjectReportRow(
            subject_name=subj.name,
            section=subj.section,
            classwork=float(score.classwork),
            homework=float(score.homework),
            first_assessment=float(score.first_assessment),
            second_assessment=float(score.second_assessment),
            exam=float(score.exam_score),
            mid_term_drills_obtainable=MID_TERM_DRILLS_OBTAINABLE,
            exams_obtainable=EXAMS_OBTAINABLE,
            total=total,
            grade=grade,
            remark=remark,
            position_in_class=position,
            class_highest=highest,
            class_lowest=lowest,
            class_average=average,
        ))
        totals.append(total)

    sort_subject_rows(subject_rows)

    overall_total = sum(totals)
    subject_count = len(totals)
    max_total = 100 * subject_count
    overall_average = round(overall_total / subject_count, 2) if subject_count else 0
    overall_position = _overall_position_in_class_from_scores(
        classmate_scores, overall_total
    )

    fm_remark = (
        adj_map.get((None, "form_master_remark"))
        or _pick_remark(overall_average, "form_master")
    )
    pr_remark = (
        adj_map.get((None, "principal_remark"))
        or _pick_remark(overall_average, "principal")
    )

    report = {
        "student": student,
        "term": term,
        "academic_year": academic_year,
        "subjects": [_row_to_dict(r) for r in subject_rows],
        "total": overall_total,
        "max_total": max_total,
        "average": overall_average,
        "position_in_class": overall_position,
        "form_master_remark": fm_remark,
        "principal_remark": pr_remark,
        "class_size": classmates.count(),
    }
    _attach_header_meta(report, student)
    return report


def sort_subject_rows(rows: List[SubjectReportRow]) -> None:
    """Sort by section then by SubjectOrder display_order, then by name."""
    section_order = {"core": 0, "elective": 1, "vocational": 2}
    ordering_index = {row.subject.id: row.display_order for row in SubjectOrder.objects.all()}

    def _sort_key(r):
        order = ordering_index.get(_id_for_name(r.subject_name), 99)
        return (section_order.get(r.section, 9), order, r.subject_name)
    rows.sort(key=_sort_key)


def _overall_position_in_class_from_scores(
    classmate_scores: List[SubjectScore], target_total: float
) -> int:
    """Compute the position of the target total within all classmates' totals,
    given a flat list of pre-loaded classmate SubjectScore rows."""
    student_totals: Dict[int, float] = {}
    for s in classmate_scores:
        student_totals[s.student_id] = student_totals.get(s.student_id, 0) + float(_total(s))
    totals_sorted = sorted(student_totals.values(), reverse=True)
    position = 1
    last = None
    for i, t in enumerate(totals_sorted, start=1):
        if last is None or t != last:
            position = i
            last = t
        if t == target_total:
            return position
    return position


def _attach_header_meta(report: Dict, student: Optional[Student] = None) -> None:
    """Populate the report's header-meta keys.

    Average age precedence: per-class override (ClassProfile) → School
    singleton → live DOB-derived average. No. of pupils precedence:
    School singleton → live Student count.
    """
    school = School.get_solo()
    report["term_ending_date"] = school.term_ending_date
    report["next_term_begins"] = school.next_term_begins

    # Average age of class precedence: per-class override → global → live DOB.
    avg_age = None
    if student is not None:
        from results.models import ClassProfile
        per_class = (
            ClassProfile.objects
            .filter(class_name=student.class_name)
            .values_list("average_age_of_class", flat=True)
            .first()
        )
        avg_age = per_class  # may be None
    if avg_age is None:
        avg_age = school.average_age_of_class
    if avg_age is None and student is not None:
        class_qs = Student.objects.filter(class_name=student.class_name)
        dob_qs = class_qs.exclude(date_of_birth__isnull=True).values_list("date_of_birth", flat=True)
        today = date.today()
        ages = []
        for dob in dob_qs:
            yrs = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            ages.append(yrs)
        if ages:
            avg_age = round(sum(ages) / len(ages), 1)
    report["average_age_of_class"] = avg_age

    # No. of pupils falls through from School to live count when blank.
    pupils = school.no_of_pupils_in_class
    if pupils is None and student is not None:
        pupils = Student.objects.filter(class_name=student.class_name).count()
    report["no_of_pupils_in_class"] = pupils


def _adjustments_map(student: Student, term: str, academic_year: str) -> Dict[Tuple[Optional[int], str], str]:
    """{(subject_id_or_None, kind): value} for this student's overrides."""
    rows = ReportCardAdjustment.objects.filter(
        student=student, term=term, academic_year=academic_year
    )
    return {(r.subject_id, r.kind): r.value for r in rows}


def _id_for_name(name: str) -> int:
    from results.models import Subject
    return Subject.objects.filter(name=name).values_list("id", flat=True).first() or 0


def _total(score: SubjectScore) -> Decimal:
    return score.total_ca + score.exam_score


def _position_in_class(per_subject_scores: List[SubjectScore], target: SubjectScore) -> int:
    """Return 1-based position of `target` among `per_subject_scores` (sorted by total desc)."""
    target_total = _total(target)
    sorted_totals = sorted([_total(s) for s in per_subject_scores], reverse=True)
    # Position = 1-based index of target_total in the sorted list. We use
    # "competition ranking" (1224) so ties get the same position.
    position = 1
    last_total = None
    for i, t in enumerate(sorted_totals, start=1):
        if last_total is None or t != last_total:
            position = i
            last_total = t
        if t == target_total:
            return position
    return position


def _overall_position_in_class(classmates_qs, term, academic_year, target_total) -> int:
    """Compute the position of the target total within all classmates' totals."""
    all_class_scores = SubjectScore.objects.filter(
        student__in=classmates_qs, term=term, academic_year=academic_year
    ).select_related("student")
    student_totals: Dict[int, float] = {}
    for s in all_class_scores:
        student_totals[s.student_id] = student_totals.get(s.student_id, 0) + float(_total(s))
    totals_sorted = sorted(student_totals.values(), reverse=True)
    position = 1
    last = None
    for i, t in enumerate(totals_sorted, start=1):
        if last is None or t != last:
            position = i
            last = t
        if t == target_total:
            return position
    return position


def _grade(total: float) -> tuple[str, str]:
    band = GradeBand.objects.filter(min_score__lte=int(total), max_score__gte=int(total)).first()
    if band:
        return band.letter, band.remark
    return "", ""


def _pick_remark(average: float, role: str) -> str:
    rt = RemarkTemplate.objects.filter(
        role=role,
        min_average__lte=int(average),
        max_average__gte=int(average),
    ).first()
    return rt.remark_text if rt else ""


def _empty_report(student: Student, term: str, academic_year: str) -> Dict:
    return {
        "student": student,
        "term": term,
        "academic_year": academic_year,
        "subjects": [],
        "total": 0,
        "max_total": 0,
        "average": 0.0,
        "position_in_class": 0,
        "form_master_remark": "",
        "principal_remark": "",
        "class_size": Student.objects.filter(class_name=student.class_name).count(),
        "term_ending_date": None,
        "next_term_begins": None,
        "average_age_of_class": None,
        "no_of_pupils_in_class": None,
    }


def _row_to_dict(r: SubjectReportRow) -> Dict:
    return {
        "subject_name": r.subject_name,
        "section": r.section,
        "classwork": _format_number(r.classwork),
        "homework": _format_number(r.homework),
        "first_assessment": _format_number(r.first_assessment),
        "second_assessment": _format_number(r.second_assessment),
        "exam": _format_number(r.exam),
        "mid_term_drills_obtainable": r.mid_term_drills_obtainable,
        "exams_obtainable": r.exams_obtainable,
        "total": _format_number(r.total),
        "grade": r.grade,
        "remark": r.remark,
        "position_in_class": r.position_in_class,
        "class_highest": _format_number(r.class_highest),
        "class_lowest": _format_number(r.class_lowest),
        "class_average": _format_number(r.class_average),
    }


def build_class_reports(class_name: str, *, term: str, academic_year: str) -> List[Dict]:
    """Build a report for every student in a class. Used by the bulk print view."""
    students = list(Student.objects.filter(class_name=class_name))
    return [build_report(s, term=term, academic_year=academic_year) for s in students]


def build_all_reports(*, term: str, academic_year: str) -> List[Dict]:
    """Build a report for every student. Used by the bulk print-all view."""
    students = list(Student.objects.all())
    return [build_report(s, term=term, academic_year=academic_year) for s in students]


def build_class_cumulative_reports(class_name: str, *, academic_year: str) -> List[Dict]:
    """Build a cumulative report for every student in a class."""
    students = list(Student.objects.filter(class_name=class_name))
    return [build_cumulative_report(s, academic_year=academic_year) for s in students]


def build_all_cumulative_reports(*, academic_year: str) -> List[Dict]:
    """Build a cumulative report for every student."""
    students = list(Student.objects.all())
    return [build_cumulative_report(s, academic_year=academic_year) for s in students]