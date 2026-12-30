"""Pure evaluation calculations with explicit intermediate values."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable


@dataclass(frozen=True)
class EvaluationRules:
    work_plan_weight: Decimal = Decimal("60")
    time_commitment_weight: Decimal = Decimal("20")
    innovation_weight: Decimal = Decimal("10")
    teamwork_weight: Decimal = Decimal("10")
    half_day_leave_factor: Decimal = Decimal("0.5")
    grade_a_minimum: Decimal = Decimal("90")
    grade_b_minimum: Decimal = Decimal("80")
    grade_c_minimum: Decimal = Decimal("70")
    rounding_precision: int = 2

    def __post_init__(self) -> None:
        weights = (
            self.work_plan_weight,
            self.time_commitment_weight,
            self.innovation_weight,
            self.teamwork_weight,
        )
        if any(weight < 0 for weight in weights) or sum(weights, Decimal("0")) != Decimal("100"):
            raise ValueError("Evaluation weights must be nonnegative and total 100.")
        if not Decimal("0") <= self.half_day_leave_factor <= Decimal("1"):
            raise ValueError("The half-day leave factor must be from 0 to 1.")
        if not (
            self.grade_a_minimum > self.grade_b_minimum > self.grade_c_minimum >= 0
        ):
            raise ValueError("Grade thresholds must descend from A to C.")
        if self.grade_a_minimum > 100:
            raise ValueError("Grade thresholds cannot exceed 100.")
        if not 0 <= self.rounding_precision <= 4:
            raise ValueError("Rounding precision must be from 0 to 4.")


def _decimal(value: Decimal | int | str | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _round(value: Decimal, precision: int) -> Decimal:
    quantum = Decimal("1").scaleb(-precision)
    return value.quantize(quantum, rounding=ROUND_HALF_UP)


def _as_text(value: Decimal | None) -> str | None:
    return str(value) if value is not None else None


def grade_for_score(score: Decimal | None, rules: EvaluationRules) -> str | None:
    """Return a grade for an already rounded score."""
    if score is None:
        return None
    rounded = _round(score, rules.rounding_precision)
    if rounded >= rules.grade_a_minimum:
        return "A"
    if rounded >= rules.grade_b_minimum:
        return "B"
    if rounded >= rules.grade_c_minimum:
        return "C"
    return "D"


def calculate_monthly_score(
    *,
    planned_tasks: int,
    approved_tasks: int,
    working_days: Decimal | int | str | None,
    full_day_leave: Decimal | int | str = Decimal("0"),
    half_day_leave: Decimal | int | str = Decimal("0"),
    sick_leave: Decimal | int | str = Decimal("0"),
    present_days_override: Decimal | int | str | None = None,
    working_hours: Decimal | int | str | None = None,
    innovation_score: Decimal | int | str | None,
    teamwork_score: Decimal | int | str | None,
    rules: EvaluationRules,
) -> dict[str, object]:
    """Calculate a month without querying models or touching Django state."""
    if planned_tasks < 0 or approved_tasks < 0 or approved_tasks > planned_tasks:
        raise ValueError("Task counts must satisfy 0 <= approved_tasks <= planned_tasks.")
    if planned_tasks == 0:
        status = "not_evaluated"
    else:
        status = "provisional"

    full_leave = _decimal(full_day_leave)
    half_leave = _decimal(half_day_leave)
    sick = _decimal(sick_leave)
    working = _decimal(working_days)
    present_override = _decimal(present_days_override)
    hours = _decimal(working_hours)
    innovation = _decimal(innovation_score)
    teamwork = _decimal(teamwork_score)
    if full_leave is None or half_leave is None or sick is None:
        raise ValueError("Leave inputs are required.")
    if innovation is not None and innovation < 0:
        raise ValueError("Innovation score cannot be negative.")
    if teamwork is not None and teamwork < 0:
        raise ValueError("Teamwork score cannot be negative.")
    if min(full_leave, half_leave, sick) < 0:
        raise ValueError("Leave values cannot be negative.")
    if working is not None and working <= 0:
        raise ValueError("Working days must be greater than zero.")
    if present_override is not None and (
        present_override < 0 or (working is not None and present_override > working)
    ):
        raise ValueError("Recorded present days must be between zero and working days.")
    if hours is not None and hours < 0:
        raise ValueError("Working hours cannot be negative.")
    if innovation is not None and innovation > rules.innovation_weight:
        raise ValueError("Innovation score exceeds its configured weight.")
    if teamwork is not None and teamwork > rules.teamwork_weight:
        raise ValueError("Teamwork score exceeds its configured weight.")

    work_ratio = (
        Decimal(approved_tasks) / Decimal(planned_tasks)
        if planned_tasks
        else None
    )
    work_unrounded = (
        work_ratio * rules.work_plan_weight
        if work_ratio is not None
        else None
    )
    work_score = _round(work_unrounded, rules.rounding_precision) if work_unrounded is not None else None

    leave_days = full_leave + sick + half_leave * rules.half_day_leave_factor
    present_days = (
        present_override
        if present_override is not None
        else working - leave_days if working is not None else None
    )
    if present_days is not None and present_days < 0:
        raise ValueError("Leave days cannot exceed total working days.")
    time_ratio = present_days / working if present_days is not None and working is not None else None
    time_unrounded = (
        time_ratio * rules.time_commitment_weight
        if time_ratio is not None
        else None
    )
    time_score = (
        _round(time_unrounded, rules.rounding_precision)
        if time_unrounded is not None
        else None
    )

    missing_inputs = []
    if planned_tasks == 0:
        missing_inputs.append("planned_tasks")
    if working is None:
        missing_inputs.append("attendance")
    if innovation is None:
        missing_inputs.append("innovation_score")
    if teamwork is None:
        missing_inputs.append("teamwork_score")

    total_unrounded = None
    total_score = None
    grade = None
    if (
        planned_tasks > 0
        and work_unrounded is not None
        and time_unrounded is not None
        and innovation is not None
        and teamwork is not None
    ):
        total_unrounded = work_unrounded + time_unrounded + innovation + teamwork
        total_score = _round(total_unrounded, rules.rounding_precision)
        grade = grade_for_score(total_score, rules)
        status = "calculated"

    return {
        "status": status,
        "planned_tasks": planned_tasks,
        "approved_tasks": approved_tasks,
        "weights": {
            "work_plan": _as_text(rules.work_plan_weight),
            "time_commitment": _as_text(rules.time_commitment_weight),
            "innovation": _as_text(rules.innovation_weight),
            "teamwork": _as_text(rules.teamwork_weight),
        },
        "work_plan": {
            "numerator": approved_tasks,
            "denominator": planned_tasks,
            "approval_ratio": _as_text(work_ratio),
            "weight": _as_text(rules.work_plan_weight),
            "unrounded_score": _as_text(work_unrounded),
            "score": _as_text(work_score),
        },
        "time_commitment": {
            "working_days": _as_text(working),
            "working_hours": _as_text(hours),
            "full_day_leave": _as_text(full_leave),
            "half_day_leave": _as_text(half_leave),
            "half_day_leave_factor": _as_text(rules.half_day_leave_factor),
            "sick_leave": _as_text(sick),
            "leave_days": _as_text(leave_days),
            "present_days": _as_text(present_days),
            "present_ratio": _as_text(time_ratio),
            "weight": _as_text(rules.time_commitment_weight),
            "unrounded_score": _as_text(time_unrounded),
            "score": _as_text(time_score),
        },
        "innovation": {
            "entered_score": _as_text(innovation),
            "cap": _as_text(rules.innovation_weight),
            "score": _as_text(innovation),
        },
        "teamwork": {
            "entered_score": _as_text(teamwork),
            "cap": _as_text(rules.teamwork_weight),
            "score": _as_text(teamwork),
        },
        "total": {
            "unrounded_score": _as_text(total_unrounded),
            "rounded_score": _as_text(total_score),
        },
        "grade": grade,
        "missing_inputs": missing_inputs,
    }


def calculate_period_average(
    scores: Iterable[Decimal | int | str | None],
    *,
    required_count: int,
    rules: EvaluationRules,
) -> dict[str, object]:
    """Average available final scores and mark incomplete periods provisional."""
    values = [_decimal(score) for score in scores]
    included = [score for score in values if score is not None]
    if required_count < 1:
        raise ValueError("required_count must be at least one.")
    if len(values) > required_count:
        raise ValueError("The number of period scores cannot exceed required_count.")
    average = (
        sum(included, Decimal("0")) / Decimal(len(included))
        if included
        else None
    )
    rounded = _round(average, rules.rounding_precision) if average is not None else None
    return {
        "status": "not_evaluated" if rounded is None else (
            "final" if len(included) == required_count else "provisional"
        ),
        "included_count": len(included),
        "required_count": required_count,
        "unrounded_average": _as_text(average),
        "average_score": _as_text(rounded),
        "grade": grade_for_score(rounded, rules),
    }


def calculate_quarterly_average(
    monthly_final_scores: Iterable[Decimal | int | str | None],
    *,
    rules: EvaluationRules,
) -> dict[str, object]:
    """Average a quarter's three monthly final scores."""
    return calculate_period_average(
        monthly_final_scores,
        required_count=3,
        rules=rules,
    )


def calculate_annual_average(
    quarter_results: Iterable[dict[str, object]],
    *,
    rules: EvaluationRules,
) -> dict[str, object]:
    """Average available quarter scores, preserving provisional state."""
    quarters = list(quarter_results)
    scores = [quarter.get("average_score") for quarter in quarters]
    result = calculate_period_average(scores, required_count=4, rules=rules)
    if result["status"] != "not_evaluated" and any(
        quarter.get("status") == "provisional" for quarter in quarters
    ):
        result["status"] = "provisional"
    return result
