from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent
from calendar_app.models import CalendarMonth, CalendarWeek
from notifications.models import Notification
from organisation.models import SupervisorAssignment
from planning.models import (
    DailyWorkEntry,
    DailyWorkReviewRecord,
    DailyWorkSubmission,
    MonthlyPlan,
    Task,
    WeeklyPlan,
)


def _employee():
    user = create_test_user(must_change_password=False)
    user.groups.add(Group.objects.get(name="Employee"))
    profile = EmployeeProfile.objects.create(user=user)
    return user, profile


def _supervisor():
    user = create_test_user(must_change_password=False)
    user.groups.add(Group.objects.get(name="Supervisor"))
    return user


def _task(employee, profile):
    today = timezone.localdate()
    month, _ = CalendarMonth.objects.get_or_create(
        bs_year=2083,
        month_number=1,
        defaults={
            "name": "Baisakh",
            "ad_start": today - timedelta(days=10),
            "ad_end": today + timedelta(days=20),
        },
    )
    week, _ = CalendarWeek.objects.get_or_create(
        bs_year=2083,
        week_number=1,
        defaults={
            "start_date": today - timedelta(days=3),
            "end_date": today + timedelta(days=3),
        },
    )
    monthly_plan = MonthlyPlan.objects.create(
        employee=profile,
        calendar_month=month,
    )
    weekly_plan = WeeklyPlan.objects.create(
        monthly_plan=monthly_plan,
        calendar_week=week,
    )
    return Task.objects.create(
        weekly_plan=weekly_plan,
        description="Prepare report",
        completion_day=2,
        added_by=Task.AddedBy.EMPLOYEE,
        created_by=employee,
    )


def _create_entry(client, *, work_date, task_id=None, summary="Completed analysis"):
    payload = {
        "work_date": work_date.isoformat(),
        "summary": summary,
        "details": "Reviewed source material.",
    }
    if task_id is not None:
        payload["task_id"] = task_id
    return client.post("/api/planning/daily-work/entries/", payload, format="json")


@pytest.mark.django_db
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
def test_daily_work_link_submit_request_changes_resubmit_and_approve():
    employee, profile = _employee()
    supervisor = _supervisor()
    today = timezone.localdate()
    task = _task(employee, profile)
    SupervisorAssignment.objects.create(
        employee=profile,
        supervisor=supervisor,
        valid_from=today - timedelta(days=1),
    )
    employee_client = APIClient()
    employee_client.force_authenticate(employee)
    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)

    created = _create_entry(employee_client, work_date=today, task_id=task.pk)
    assert created.status_code == 201
    entry_id = created.json()["id"]
    assert created.json()["task_id"] == task.pk
    assert created.json()["status"] == "draft"
    assert employee.audit_events.filter(
        action="planning.daily_work_entry_created"
    ).exists()

    first_submission = employee_client.post(
        f"/api/planning/daily-work/entries/{entry_id}/submit/",
        {},
        format="json",
    )
    assert first_submission.status_code == 201
    assert first_submission.json()["submission_number"] == 1
    assert first_submission.json()["task_id"] == task.pk
    assert Notification.objects.filter(
        recipient=supervisor,
        event=Notification.Event.DAILY_WORK_SUBMITTED,
    ).count() == 1
    locked = employee_client.patch(
        f"/api/planning/daily-work/entries/{entry_id}/",
        {"summary": "Edit during review"},
        format="json",
    )
    assert locked.status_code == 400

    queue = supervisor_client.get("/api/planning/daily-work/review-queue/")
    assert queue.status_code == 200
    assert [item["id"] for item in queue.json()] == [first_submission.json()["id"]]
    missing_feedback = supervisor_client.post(
        f"/api/planning/daily-work/submissions/{first_submission.json()['id']}/review/",
        {"decision": DailyWorkReviewRecord.Decision.NEEDS_CHANGES},
        format="json",
    )
    assert missing_feedback.status_code == 400
    requested_changes = supervisor_client.post(
        f"/api/planning/daily-work/submissions/{first_submission.json()['id']}/review/",
        {
            "decision": DailyWorkReviewRecord.Decision.NEEDS_CHANGES,
            "comment": "Add the final result.",
        },
        format="json",
    )
    assert requested_changes.status_code == 200
    assert requested_changes.json()["comment"] == "Add the final result."

    edited = employee_client.patch(
        f"/api/planning/daily-work/entries/{entry_id}/",
        {"summary": "Completed analysis and final result"},
        format="json",
    )
    assert edited.status_code == 200
    assert edited.json()["submission_history"][0]["summary"] == "Completed analysis"
    second_submission = employee_client.post(
        f"/api/planning/daily-work/entries/{entry_id}/submit/",
        {},
        format="json",
    )
    assert second_submission.status_code == 201
    assert second_submission.json()["submission_number"] == 2
    approved = supervisor_client.post(
        f"/api/planning/daily-work/submissions/{second_submission.json()['id']}/review/",
        {"decision": DailyWorkReviewRecord.Decision.APPROVED},
        format="json",
    )
    assert approved.status_code == 200
    assert DailyWorkSubmission.objects.filter(entry_id=entry_id).count() == 2
    assert DailyWorkReviewRecord.objects.filter(
        submission__entry_id=entry_id
    ).count() == 2
    assert DailyWorkEntry.objects.get(pk=entry_id).status == "approved"
    assert employee.audit_events.filter(
        action="planning.daily_work_submitted"
    ).count() == 2
    assert supervisor.audit_events.filter(
        action="planning.daily_work_reviewed"
    ).count() == 2
    assert AuditEvent.objects.filter(action="planning.daily_work_reviewed").count() == 2
    assert employee_client.patch(
        f"/api/planning/daily-work/entries/{entry_id}/",
        {"summary": "Change after approval"},
        format="json",
    ).status_code == 400


@pytest.mark.django_db
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
def test_employee_and_supervisor_daily_work_scope_is_enforced():
    employee_a, profile_a = _employee()
    employee_b, profile_b = _employee()
    supervisor = _supervisor()
    today = timezone.localdate()
    task_a = _task(employee_a, profile_a)
    task_b = _task(employee_b, profile_b)
    SupervisorAssignment.objects.create(
        employee=profile_a,
        supervisor=supervisor,
        valid_from=today - timedelta(days=1),
    )

    client_a = APIClient()
    client_a.force_authenticate(employee_a)
    client_b = APIClient()
    client_b.force_authenticate(employee_b)
    entry_a = _create_entry(client_a, work_date=today, task_id=task_a.pk).json()
    entry_b = _create_entry(client_b, work_date=today, task_id=task_b.pk).json()
    submitted_b = client_b.post(
        f"/api/planning/daily-work/entries/{entry_b['id']}/submit/",
        {},
        format="json",
    ).json()

    assert client_a.get("/api/planning/daily-work/entries/").json() == [entry_a]
    assert client_a.get(
        f"/api/planning/daily-work/entries/{entry_b['id']}/"
    ).status_code == 404
    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)
    visible = supervisor_client.get("/api/planning/daily-work/entries/")
    assert visible.status_code == 200
    assert [row["id"] for row in visible.json()] == [entry_a["id"]]
    assert supervisor_client.get(
        f"/api/planning/daily-work/entries/{entry_b['id']}/"
    ).status_code == 404
    assert supervisor_client.post(
        f"/api/planning/daily-work/submissions/{submitted_b['id']}/review/",
        {"decision": DailyWorkReviewRecord.Decision.APPROVED},
        format="json",
    ).status_code == 404
    assert employee_a.audit_events.filter(
        action="planning.daily_work_entry_created"
    ).exists()


@pytest.mark.django_db
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
def test_daily_work_task_link_must_belong_to_employee_and_week():
    employee, profile = _employee()
    other_employee, other_profile = _employee()
    own_task = _task(employee, profile)
    other_task = _task(other_employee, other_profile)
    client = APIClient()
    client.force_authenticate(employee)

    foreign_task = _create_entry(
        client,
        work_date=timezone.localdate(),
        task_id=other_task.pk,
    )
    assert foreign_task.status_code == 400
    assert "own weekly tasks" in str(foreign_task.json()["detail"])

    outside_week = _create_entry(
        client,
        work_date=own_task.weekly_plan.calendar_week.end_date + timedelta(days=1),
        task_id=own_task.pk,
    )
    assert outside_week.status_code == 400
    assert "linked task's week" in str(outside_week.json()["detail"])


@pytest.mark.django_db
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
def test_daily_submission_history_is_immutable():
    employee, profile = _employee()
    entry = DailyWorkEntry.objects.create(
        employee=profile,
        work_date=timezone.localdate(),
        summary="Completed analysis",
    )
    submission = DailyWorkSubmission.objects.create(
        entry=entry,
        submission_number=1,
        submitted_by=employee,
        work_date=entry.work_date,
        summary=entry.summary,
    )

    with pytest.raises(ValidationError, match="append-only"):
        submission.summary = "Changed"
        submission.save()
    with pytest.raises(ValidationError, match="cannot be deleted"):
        entry.delete()
