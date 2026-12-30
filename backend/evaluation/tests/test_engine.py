from decimal import Decimal

import pytest

from evaluation.engine import (
    EvaluationRules,
    calculate_annual_average,
    calculate_monthly_score,
    calculate_quarterly_average,
    grade_for_score,
)


@pytest.mark.parametrize(
    ("half_day_factor", "time_score", "total_score"),
    [
        (Decimal("1.0"), "18.33", "78.33"),
        (Decimal("0.5"), "18.75", "78.75"),
    ],
)
def test_monthly_golden_case_exposes_calculation_intermediates(
    half_day_factor,
    time_score,
    total_score,
):
    rules = EvaluationRules(half_day_leave_factor=half_day_factor)

    result = calculate_monthly_score(
        planned_tasks=12,
        approved_tasks=9,
        working_days=24,
        full_day_leave=1,
        half_day_leave=1,
        sick_leave=0,
        working_hours=192,
        innovation_score=7,
        teamwork_score=8,
        rules=rules,
    )

    assert result["work_plan"]["score"] == "45.00"
    assert result["time_commitment"]["score"] == time_score
    assert Decimal(result["time_commitment"]["present_days"]) == (
        Decimal("22.00") if half_day_factor == Decimal("1.0") else Decimal("22.50")
    )
    assert result["total"]["rounded_score"] == total_score
    assert result["grade"] == "C"
    assert result["time_commitment"]["working_hours"] == "192"


def test_quarter_golden_average_rounds_to_b():
    result = calculate_quarterly_average(
        [Decimal("78.33"), Decimal("85.00"), Decimal("91.50")],
        rules=EvaluationRules(),
    )

    assert result["average_score"] == "84.94"
    assert result["grade"] == "B"
    assert result["status"] == "final"


def test_empty_month_is_not_evaluated_and_does_not_divide_by_zero():
    result = calculate_monthly_score(
        planned_tasks=0,
        approved_tasks=0,
        working_days=None,
        innovation_score=None,
        teamwork_score=None,
        rules=EvaluationRules(),
    )

    assert result["status"] == "not_evaluated"
    assert result["work_plan"]["score"] is None
    assert result["time_commitment"]["score"] is None
    assert result["total"]["rounded_score"] is None
    assert result["grade"] is None


@pytest.mark.parametrize(
    ("score", "expected_grade"),
    [
        (Decimal("89.995"), "A"),
        (Decimal("79.995"), "B"),
        (Decimal("69.995"), "C"),
        (Decimal("69.994"), "D"),
    ],
)
def test_grade_uses_half_up_rounded_score_at_boundaries(score, expected_grade):
    assert grade_for_score(score, EvaluationRules()) == expected_grade


def test_period_averages_exclude_missing_scores_and_mark_provisional():
    result = calculate_quarterly_average(
        [Decimal("80.00"), None, None],
        rules=EvaluationRules(),
    )

    assert result["average_score"] == "80.00"
    assert result["grade"] == "B"
    assert result["status"] == "provisional"
    assert result["included_count"] == 1


def test_annual_average_uses_quarter_averages_and_marks_missing_quarters_provisional():
    result = calculate_annual_average(
        [
            {"average_score": "84.94", "status": "final"},
            {"average_score": "85.00", "status": "final"},
            {"average_score": None, "status": "not_evaluated"},
            {"average_score": "91.50", "status": "provisional"},
        ],
        rules=EvaluationRules(),
    )

    assert result["average_score"] == "87.15"
    assert result["grade"] == "B"
    assert result["status"] == "provisional"


def test_manual_scores_are_required_and_capped_by_their_weights():
    result = calculate_monthly_score(
        planned_tasks=1,
        approved_tasks=1,
        working_days=20,
        innovation_score=None,
        teamwork_score=10,
        rules=EvaluationRules(),
    )
    assert result["status"] == "provisional"
    assert result["total"]["rounded_score"] is None
    assert "innovation_score" in result["missing_inputs"]
    with pytest.raises(ValueError, match="Innovation score exceeds"):
        calculate_monthly_score(
            planned_tasks=1,
            approved_tasks=1,
            working_days=20,
            innovation_score=11,
            teamwork_score=10,
            rules=EvaluationRules(),
        )


def test_daily_attendance_present_days_override_monthly_leave_derived_value():
    result = calculate_monthly_score(
        planned_tasks=1,
        approved_tasks=1,
        working_days=10,
        full_day_leave=1,
        half_day_leave=0,
        sick_leave=0,
        present_days_override=3,
        innovation_score=10,
        teamwork_score=10,
        rules=EvaluationRules(),
    )

    assert result["time_commitment"]["present_days"] == "3"
    assert result["time_commitment"]["score"] == "6.00"
