from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet

from accounts.models import EmployeeProfile, User
from accounts.role_services import has_permission, require_permission
from accounts.scopes import scope_employee_profiles
from audit.services import record_event
from calendar_app.models import CalendarDay, CalendarMonth, Holiday
from evaluation.models import EvaluationConfig

from attendance.models import AttendanceHistory, AttendanceRecord, DailyAttendance
from leave.models import LeaveApplication


def evaluation_config_for_month(calendar_month: CalendarMonth) -> EvaluationConfig:
    """Return the immutable settings effective when a Nepali month begins."""
    config = EvaluationConfig.objects.filter(
        effective_from__lte=calendar_month.ad_start,
    ).order_by("-effective_from").first()
    if config is None:
        raise ValidationError("No evaluation settings are configured for this month.")
    return config


def latest_attendance_record(
    employee: EmployeeProfile,
    calendar_month: CalendarMonth,
    *,
    for_update: bool = False,
) -> AttendanceRecord | None:
    """Return the latest version of one employee's monthly attendance."""
    records = AttendanceRecord.objects.filter(
        employee=employee,
        calendar_month=calendar_month,
    ).order_by("-revision")
    if for_update:
        records = records.select_for_update()
    return records.first()


@transaction.atomic
def record_attendance(
    *,
    actor: User,
    employee: EmployeeProfile,
    calendar_month: CalendarMonth,
    full_day_leave: Decimal,
    half_day_leave: Decimal,
    sick_leave: Decimal,
    total_working_days: Decimal,
    total_working_hours: Decimal,
) -> AttendanceRecord:
    """Append an HR-entered attendance version and audit its source values."""
    require_permission(actor, "attendance.manage")
    EmployeeProfile.objects.select_for_update().get(pk=employee.pk)
    config = evaluation_config_for_month(calendar_month)
    leave_days = (
        full_day_leave
        + sick_leave
        + half_day_leave * config.half_day_leave_factor
    )
    if total_working_days <= 0:
        raise ValidationError("Total working days must be greater than zero.")
    if leave_days > total_working_days:
        raise ValidationError("Leave days cannot exceed total working days.")
    if total_working_hours < 0:
        raise ValidationError("Total working hours cannot be negative.")
    if min(full_day_leave, half_day_leave, sick_leave) < 0:
        raise ValidationError("Leave values cannot be negative.")

    previous = latest_attendance_record(employee, calendar_month, for_update=True)
    if previous and previous.source == "daily":
        raise ValidationError(
            "This month's attendance is calculated from daily records and cannot be replaced manually."
        )
    record = AttendanceRecord(
        employee=employee,
        calendar_month=calendar_month,
        revision=(previous.revision + 1) if previous else 1,
        supersedes=previous,
        full_day_leave=full_day_leave,
        half_day_leave=half_day_leave,
        sick_leave=sick_leave,
        total_working_days=total_working_days,
        total_working_hours=total_working_hours,
        recorded_by=actor,
    )
    try:
        record.save()
    except IntegrityError as error:
        raise ValidationError("Attendance was updated at the same time; reload and try again.") from error

    record_event(
        actor=actor,
        action="attendance.record_created" if previous is None else "attendance.record_corrected",
        subject=record,
        details={
            "employee_id": employee.pk,
            "calendar_month_id": calendar_month.pk,
            "revision": record.revision,
            "supersedes_id": previous.pk if previous else None,
        },
    )
    return record


def scoped_attendance_records(user: User) -> QuerySet[AttendanceRecord]:
    """Return attendance versions within the caller's permission scope."""
    from accounts.scopes import scope_employee_profiles

    employees = scope_employee_profiles(
        EmployeeProfile.objects.all(),
        user,
        own_permission="attendance.view_own",
        team_permissions=("attendance.view_team",),
        all_permission="attendance.view_all",
    )
    if has_permission(user, "attendance.manage"):
        employees = EmployeeProfile.objects.all()
    return AttendanceRecord.objects.filter(employee__in=employees).select_related(
        "employee__user",
        "calendar_month",
        "recorded_by",
    )


def _working_day(ad_date: date) -> tuple[bool, str]:
    """Return whether a date is a working day and its calendar status label."""
    calendar_day = CalendarDay.objects.filter(ad_date=ad_date).select_related("holiday").first()
    if calendar_day and calendar_day.holiday_id:
        return False, DailyAttendance.Status.HOLIDAY
    if calendar_day and calendar_day.is_weekend:
        return False, DailyAttendance.Status.WEEKEND
    if not calendar_day and Holiday.objects.filter(ad_date=ad_date).exists():
        return False, DailyAttendance.Status.HOLIDAY
    if not calendar_day and ad_date.weekday() == 5:
        return False, DailyAttendance.Status.WEEKEND
    return True, ""


def _approved_leave_status(employee_id: int, ad_date: date) -> str | None:
    """Return the approved leave status for the date, if any."""
    leave = LeaveApplication.objects.filter(
        employee_id=employee_id,
        status=LeaveApplication.Status.APPROVED,
        start_date__lte=ad_date,
        end_date__gte=ad_date,
    ).select_related("leave_type").first()
    if leave is None:
        return None
    if leave.leave_type.code == "sick":
        return DailyAttendance.Status.SICK_LEAVE
    return DailyAttendance.Status.FULL_DAY_LEAVE


def daily_attendance_for_date(actor: User, ad_date: date) -> list[dict[str, object]]:
    """List visible active employees with saved or suggested attendance for a date."""
    employees = scope_employee_profiles(
        EmployeeProfile.objects.select_related("user", "department", "designation").filter(
            user__is_active=True,
        ),
        actor,
        own_permission="attendance.view_own",
        team_permissions=("attendance.view_team",),
        all_permission="attendance.view_all",
    )
    if has_permission(actor, "attendance.manage"):
        employees = EmployeeProfile.objects.select_related(
            "user", "department", "designation"
        ).filter(user__is_active=True)
    employees = employees.filter(
        Q(started_on__isnull=True) | Q(started_on__lte=ad_date)
    ).order_by("user__last_name", "user__first_name", "user__username")

    working_day, calendar_status = _working_day(ad_date)
    saved_records = {
        row.employee_id: row
        for row in DailyAttendance.objects.filter(
            employee__in=employees,
            attendance_date=ad_date,
        ).select_related("employee__user", "employee__department", "employee__designation")
    }
    approved_statuses = {}
    for leave in LeaveApplication.objects.filter(
        employee__in=employees,
        status=LeaveApplication.Status.APPROVED,
        start_date__lte=ad_date,
        end_date__gte=ad_date,
    ).select_related("leave_type"):
        approved_statuses[leave.employee_id] = (
            DailyAttendance.Status.SICK_LEAVE
            if leave.leave_type.code == "sick"
            else DailyAttendance.Status.FULL_DAY_LEAVE
        )
    results = []
    for employee in employees:
        saved = saved_records.get(employee.pk)
        approved_status = approved_statuses.get(employee.pk) if working_day else None
        suggested_status = calendar_status if not working_day else approved_status
        results.append(
            {
                "employee": employee,
                "attendance": saved,
                "suggested_status": suggested_status,
                "approved_leave": approved_status is not None,
                "is_working_day": working_day,
            }
        )
    return results


def _monthly_calendar_for_date(ad_date: date) -> CalendarMonth:
    try:
        return CalendarMonth.objects.get(ad_start__lte=ad_date, ad_end__gte=ad_date)
    except CalendarMonth.DoesNotExist as error:
        raise ValidationError("No Nepali calendar month is configured for this date.") from error


def _working_hours(check_in, check_out) -> Decimal:
    if check_in is None or check_out is None:
        return Decimal("0")
    start = datetime.combine(date.min, check_in)
    end = datetime.combine(date.min, check_out)
    if end <= start:
        raise ValidationError({"check_out": "Check-out must be later than check-in."})
    seconds = Decimal(str((end - start).total_seconds()))
    return (seconds / Decimal("3600")).quantize(Decimal("0.01"))


def _attendance_values(attendance: DailyAttendance) -> dict[str, object]:
    return {
        "status": attendance.status,
        "check_in": attendance.check_in.isoformat() if attendance.check_in else None,
        "check_out": attendance.check_out.isoformat() if attendance.check_out else None,
        "working_hours": str(attendance.working_hours),
        "remarks": attendance.remarks,
    }


@transaction.atomic
def record_daily_attendance(
    *,
    actor: User,
    employee: EmployeeProfile,
    attendance_date: date,
    status: str,
    check_in=None,
    check_out=None,
    remarks: str = "",
    reason: str = "",
) -> DailyAttendance:
    """Create or correct a daily attendance record and refresh its monthly revision."""
    require_permission(actor, "attendance.manage")
    employee = EmployeeProfile.objects.select_for_update().select_related("user").get(
        pk=employee.pk
    )
    if not employee.user.is_active:
        raise ValidationError("Attendance can only be recorded for active employees.")
    if employee.started_on and attendance_date < employee.started_on:
        raise ValidationError("Attendance cannot be recorded before the employee's start date.")
    if status not in DailyAttendance.Status.values:
        raise ValidationError("Choose a valid attendance status.")

    working_day, calendar_status = _working_day(attendance_date)
    if status == DailyAttendance.Status.WEEKEND and calendar_status != status:
        raise ValidationError("This date is not a weekend.")
    if status == DailyAttendance.Status.HOLIDAY and calendar_status != status:
        raise ValidationError("This date is not a holiday.")
    approved_status = _approved_leave_status(employee.pk, attendance_date)
    if working_day and approved_status and status != approved_status:
        raise ValidationError(
            f"Approved leave requires the attendance status '{approved_status}'."
        )
    if not working_day and calendar_status and status not in (
        calendar_status,
        DailyAttendance.Status.PRESENT,
    ):
        raise ValidationError("Choose the calendar status for this non-working date.")
    if status not in (
        DailyAttendance.Status.PRESENT,
        DailyAttendance.Status.HALF_DAY,
    ) and (check_in is not None or check_out is not None):
        raise ValidationError("Check-in and check-out times are only valid for Present or Half Day.")

    normalized_remarks = remarks.strip()
    normalized_reason = reason.strip()
    if len(normalized_remarks) > 500 or len(normalized_reason) > 500:
        raise ValidationError("Remarks and correction reasons must be 500 characters or fewer.")
    hours = _working_hours(check_in, check_out)
    try:
        attendance = DailyAttendance.objects.select_for_update().get(
            employee=employee,
            attendance_date=attendance_date,
        )
        is_new = False
    except DailyAttendance.DoesNotExist:
        attendance = DailyAttendance(employee=employee, attendance_date=attendance_date)
        is_new = True

    previous_values = _attendance_values(attendance) if not is_new else {}
    previous_status = attendance.status if not is_new else ""
    changes = (
        is_new
        or attendance.status != status
        or attendance.check_in != check_in
        or attendance.check_out != check_out
        or attendance.working_hours != hours
        or attendance.remarks != normalized_remarks
    )
    if not changes:
        return attendance
    if not is_new and not normalized_reason:
        raise ValidationError({"reason": "A reason is required to correct saved attendance."})

    attendance.status = status
    attendance.check_in = check_in
    attendance.check_out = check_out
    attendance.working_hours = hours
    attendance.remarks = normalized_remarks
    attendance.recorded_by = actor
    try:
        attendance.save()
    except IntegrityError as error:
        raise ValidationError("Attendance was saved concurrently; reload and try again.") from error

    AttendanceHistory.objects.create(
        attendance=attendance,
        previous_status=previous_status,
        new_status=status,
        previous_values=previous_values,
        new_values=_attendance_values(attendance),
        changed_by=actor,
        reason=normalized_reason,
    )
    record_event(
        actor=actor,
        action="attendance.daily_created" if is_new else "attendance.daily_corrected",
        subject=attendance,
        details={
            "employee_id": employee.pk,
            "attendance_date": attendance_date.isoformat(),
            "previous_status": previous_status or None,
            "new_status": status,
            "reason": normalized_reason,
        },
    )
    recalculate_monthly_attendance(
        employee=employee,
        calendar_month=_monthly_calendar_for_date(attendance_date),
        actor=actor,
    )
    return attendance


@transaction.atomic
def reconcile_approved_leave(
    *,
    employee: EmployeeProfile,
    leave_application: LeaveApplication,
    actor: User,
) -> None:
    """Apply approved leave to conflicting saved attendance with an audit trail."""
    leave_status = (
        DailyAttendance.Status.SICK_LEAVE
        if leave_application.leave_type.code == "sick"
        else DailyAttendance.Status.FULL_DAY_LEAVE
    )
    records = DailyAttendance.objects.select_for_update().filter(
        employee=employee,
        attendance_date__gte=leave_application.start_date,
        attendance_date__lte=leave_application.end_date,
    )
    reason = f"Approved leave application {leave_application.pk}."
    for attendance in records:
        working_day, _ = _working_day(attendance.attendance_date)
        if not working_day or attendance.status == leave_status:
            continue
        previous_values = _attendance_values(attendance)
        previous_status = attendance.status
        attendance.status = leave_status
        attendance.check_in = None
        attendance.check_out = None
        attendance.working_hours = Decimal("0")
        attendance.recorded_by = actor
        attendance.save(update_fields=[
            "status", "check_in", "check_out", "working_hours", "recorded_by", "updated_at"
        ])
        AttendanceHistory.objects.create(
            attendance=attendance,
            previous_status=previous_status,
            new_status=leave_status,
            previous_values=previous_values,
            new_values=_attendance_values(attendance),
            changed_by=actor,
            reason=reason,
        )
        record_event(
            actor=actor,
            action="attendance.daily_leave_applied",
            subject=attendance,
            details={
                "leave_application_id": leave_application.pk,
                "previous_status": previous_status,
                "new_status": leave_status,
            },
        )
    recalculate_attendance_for_leave(
        employee=employee,
        start_date=leave_application.start_date,
        end_date=leave_application.end_date,
        actor=actor,
    )


@transaction.atomic
def restore_cancelled_approved_leave(
    *,
    employee: EmployeeProfile,
    leave_application: LeaveApplication,
    actor: User,
) -> None:
    """Restore only attendance values that were changed by this leave approval."""
    reason = f"Approved leave application {leave_application.pk}."
    records = DailyAttendance.objects.select_for_update().filter(
        employee=employee,
        attendance_date__gte=leave_application.start_date,
        attendance_date__lte=leave_application.end_date,
    )
    for attendance in records:
        latest_history = attendance.history.first()
        if latest_history is None or latest_history.reason != reason:
            continue
        previous_values = latest_history.previous_values
        current_values = _attendance_values(attendance)
        attendance.status = previous_values["status"]
        attendance.check_in = (
            time.fromisoformat(previous_values["check_in"])
            if previous_values.get("check_in")
            else None
        )
        attendance.check_out = (
            time.fromisoformat(previous_values["check_out"])
            if previous_values.get("check_out")
            else None
        )
        attendance.working_hours = Decimal(previous_values["working_hours"])
        attendance.remarks = previous_values["remarks"]
        attendance.recorded_by = actor
        attendance.save(update_fields=[
            "status", "check_in", "check_out", "working_hours", "remarks",
            "recorded_by", "updated_at",
        ])
        AttendanceHistory.objects.create(
            attendance=attendance,
            previous_status=current_values["status"],
            new_status=attendance.status,
            previous_values=current_values,
            new_values=_attendance_values(attendance),
            changed_by=actor,
            reason=f"Approved leave application {leave_application.pk} cancelled.",
        )
        record_event(
            actor=actor,
            action="attendance.daily_leave_cancelled",
            subject=attendance,
            details={
                "leave_application_id": leave_application.pk,
                "previous_status": current_values["status"],
                "new_status": attendance.status,
            },
        )
    recalculate_attendance_for_leave(
        employee=employee,
        start_date=leave_application.start_date,
        end_date=leave_application.end_date,
        actor=actor,
    )


def recalculate_monthly_attendance(
    *,
    employee: EmployeeProfile,
    calendar_month: CalendarMonth,
    actor: User,
) -> AttendanceRecord | None:
    """Append a daily-derived monthly attendance version when its totals change."""
    config = evaluation_config_for_month(calendar_month)
    start_date = max(
        calendar_month.ad_start,
        employee.started_on or calendar_month.ad_start,
    )
    if start_date > calendar_month.ad_end:
        return latest_attendance_record(employee, calendar_month)

    day_count = Decimal("0")
    present_count = Decimal("0")
    absent_count = Decimal("0")
    full_leave = Decimal("0")
    sick_leave = Decimal("0")
    half_leave = Decimal("0")
    hours = Decimal("0")
    calendar_days = {
        row.ad_date: row
        for row in CalendarDay.objects.filter(
            ad_date__gte=start_date,
            ad_date__lte=calendar_month.ad_end,
        ).select_related("holiday")
    }
    holiday_dates = set(
        Holiday.objects.filter(
            ad_date__gte=start_date,
            ad_date__lte=calendar_month.ad_end,
        ).values_list("ad_date", flat=True)
    )
    daily_records = {
        row.attendance_date: row
        for row in DailyAttendance.objects.filter(
            employee=employee,
            attendance_date__gte=start_date,
            attendance_date__lte=calendar_month.ad_end,
        )
    }
    approved_leaves = list(
        LeaveApplication.objects.filter(
            employee=employee,
            status=LeaveApplication.Status.APPROVED,
            start_date__lte=calendar_month.ad_end,
            end_date__gte=start_date,
        ).select_related("leave_type")
    )

    ad_date = start_date
    while ad_date <= calendar_month.ad_end:
        calendar_day = calendar_days.get(ad_date)
        if calendar_day and calendar_day.holiday_id:
            working_day = False
        elif calendar_day:
            working_day = not calendar_day.is_weekend
        else:
            working_day = ad_date not in holiday_dates and ad_date.weekday() != 5
        if working_day:
            day_count += 1
            attendance = daily_records.get(ad_date)
            leave = next(
                (
                    item
                    for item in approved_leaves
                    if item.start_date <= ad_date <= item.end_date
                ),
                None,
            )
            status = attendance.status if attendance else None
            if status is None and leave:
                status = (
                    DailyAttendance.Status.SICK_LEAVE
                    if leave.leave_type.code == "sick"
                    else DailyAttendance.Status.FULL_DAY_LEAVE
                )
            if status == DailyAttendance.Status.PRESENT:
                present_count += 1
            elif status == DailyAttendance.Status.ABSENT:
                absent_count += 1
            elif status == DailyAttendance.Status.HALF_DAY:
                half_leave += 1
                present_count += Decimal("1") - config.half_day_leave_factor
            elif status == DailyAttendance.Status.SICK_LEAVE:
                sick_leave += 1
            elif status == DailyAttendance.Status.FULL_DAY_LEAVE:
                full_leave += 1
            if attendance:
                hours += attendance.working_hours
        ad_date += timedelta(days=1)

    if day_count <= 0:
        return latest_attendance_record(employee, calendar_month)

    previous = latest_attendance_record(employee, calendar_month, for_update=True)
    values = {
        "full_day_leave": full_leave,
        "half_day_leave": half_leave,
        "sick_leave": sick_leave,
        "total_working_days": day_count,
        "total_working_hours": hours,
        "source": "daily",
        "daily_present_days": present_count,
        "absent_days": absent_count,
        "half_days": half_leave,
    }
    if previous and all(getattr(previous, key) == value for key, value in values.items()):
        return previous

    record = AttendanceRecord(
        employee=employee,
        calendar_month=calendar_month,
        revision=previous.revision + 1 if previous else 1,
        supersedes=previous,
        recorded_by=actor,
        **values,
    )
    record.save()
    record_event(
        actor=actor,
        action="attendance.monthly_recalculated",
        subject=record,
        details={
            "employee_id": employee.pk,
            "calendar_month_id": calendar_month.pk,
            "revision": record.revision,
            "source": "daily",
        },
    )
    return record


@transaction.atomic
def recalculate_attendance_for_leave(
    *,
    employee: EmployeeProfile,
    start_date: date,
    end_date: date,
    actor: User,
) -> None:
    """Refresh every configured month affected by an approved leave decision."""
    months = CalendarMonth.objects.filter(
        ad_start__lte=end_date,
        ad_end__gte=start_date,
    ).order_by("ad_start")
    for calendar_month in months:
        recalculate_monthly_attendance(
            employee=employee,
            calendar_month=calendar_month,
            actor=actor,
        )
