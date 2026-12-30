from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile, User
from accounts.tests.factories import create_test_user
from calendar_app.models import CalendarMonth, CalendarWeek
from notifications.models import Notification
from organisation.models import SupervisorAssignment
from evaluation.models import EvaluationConfig
from planning.models import Task, TaskRevision
from review.models import ReviewRecord


def _employee(username):
    user = create_test_user(
        username=username,
        password="Employee-password-123",
        must_change_password=False,
    )
    user.groups.add(Group.objects.get(name="Employee"))
    profile = EmployeeProfile.objects.create(user=user)
    return user, profile


def _supervisor(username):
    user = create_test_user(
        username=username,
        password="Supervisor-password-123",
        must_change_password=False,
    )
    user.groups.add(Group.objects.get(name="Supervisor"))
    return user


def _calendar():
    today = timezone.localdate()
    month = CalendarMonth.objects.create(
        bs_year=2083,
        month_number=1,
        name="Baisakh",
        ad_start=today - timedelta(days=20),
        ad_end=today + timedelta(days=20),
    )
    week = CalendarWeek.objects.create(
        bs_year=2083,
        week_number=1,
        start_date=today - timedelta(days=3),
        end_date=today + timedelta(days=2),
    )
    return month, week


def _create_plans(client, month, week):
    month_response = client.post(
        "/api/planning/monthly-plans/",
        {"calendar_month": month.pk, "goal": "Complete the monthly plan"},
        format="json",
    )
    assert month_response.status_code == 201
    plan_id = month_response.json()["id"]
    week_response = client.post(
        "/api/planning/weekly-plans/",
        {"monthly_plan": plan_id, "calendar_week": week.pk},
        format="json",
    )
    assert week_response.status_code == 201
    return plan_id, week_response.json()["id"]


def _create_task(client, weekly_plan_id, description="Prepare a project update"):
    response = client.post(
        "/api/planning/tasks/",
        {
            "weekly_plan": weekly_plan_id,
            "description": description,
            "completion_day": 3,
            "considerations": "Coordinate with the team",
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    return response.json()["id"]


@pytest.mark.django_db
def test_plan_submit_redo_resubmit_approve_workflow_preserves_history_and_notifies():
    employee, profile = _employee("workflow-employee")
    supervisor = _supervisor("workflow-supervisor")
    today = timezone.localdate()
    SupervisorAssignment.objects.create(
        employee=profile,
        supervisor=supervisor,
        valid_from=today - timedelta(days=1),
    )
    month, week = _calendar()
    employee_client = APIClient()
    employee_client.force_authenticate(employee)
    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)

    _, weekly_plan_id = _create_plans(employee_client, month, week)
    task_id = _create_task(employee_client, weekly_plan_id)

    submitted = employee_client.post(f"/api/planning/tasks/{task_id}/submit/", {}, format="json")
    assert submitted.status_code == 200
    assert submitted.json()["submission_status"] == Task.SubmissionStatus.YES
    assert Notification.objects.filter(
        recipient=supervisor,
        event=Notification.Event.REVIEW_REQUESTED,
    ).count() == 1
    locked_edit = employee_client.patch(
        f"/api/planning/tasks/{task_id}/",
        {"description": "Change while under review"},
        format="json",
    )
    assert locked_edit.status_code == 400

    queue = supervisor_client.get("/api/review/queue/")
    assert queue.status_code == 200
    assert [task["id"] for task in queue.json()] == [task_id]
    redo = supervisor_client.post(
        f"/api/review/tasks/{task_id}/",
        {"decision": ReviewRecord.Decision.REDO, "comment": "Please add the outcome."},
        format="json",
    )
    assert redo.status_code == 201
    task = Task.objects.get(pk=task_id)
    assert task.revision_number == 2
    assert task.submitted_at is None
    assert TaskRevision.objects.filter(task=task, revision_number=1).count() == 1

    edit = employee_client.patch(
        f"/api/planning/tasks/{task_id}/",
        {"description": "Prepare a project update with outcomes"},
        format="json",
    )
    assert edit.status_code == 200
    assert employee_client.post(
        f"/api/planning/tasks/{task_id}/submit/",
        {},
        format="json",
    ).status_code == 200
    approved = supervisor_client.post(
        f"/api/review/tasks/{task_id}/",
        {"decision": ReviewRecord.Decision.APPROVED, "comment": "Approved."},
        format="json",
    )
    assert approved.status_code == 201

    task.refresh_from_db()
    assert task.approved_at is not None
    assert task.revision_number == 2
    assert task.review_records.count() == 2
    assert employee_client.delete(f"/api/planning/tasks/{task_id}/").status_code == 400
    assert Notification.objects.filter(
        recipient=employee,
        event=Notification.Event.REVIEW_DONE,
    ).count() == 2
    assert Notification.objects.filter(
        recipient=supervisor,
        event=Notification.Event.REVIEW_REQUESTED,
    ).count() == 2


@pytest.mark.django_db
def test_employee_and_supervisor_api_scopes_do_not_leak_other_employees():
    employee_a, profile_a = _employee("scope-employee-a")
    employee_b, profile_b = _employee("scope-employee-b")
    supervisor = _supervisor("scope-supervisor")
    today = timezone.localdate()
    SupervisorAssignment.objects.create(
        employee=profile_a,
        supervisor=supervisor,
        valid_from=today - timedelta(days=1),
    )
    month, week = _calendar()

    employee_a_client = APIClient()
    employee_a_client.force_authenticate(employee_a)
    employee_b_client = APIClient()
    employee_b_client.force_authenticate(employee_b)
    _, week_a = _create_plans(employee_a_client, month, week)
    _, week_b = _create_plans(employee_b_client, month, week)
    task_a = _create_task(employee_a_client, week_a, "Assigned employee task")
    task_b = _create_task(employee_b_client, week_b, "Unassigned employee task")

    visible_tasks = employee_a_client.get("/api/planning/tasks/")
    assert visible_tasks.status_code == 200
    assert [task["id"] for task in visible_tasks.json()] == [task_a]
    assert employee_a_client.get(f"/api/planning/tasks/{task_b}/").status_code == 404

    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)
    visible_plans = supervisor_client.get("/api/planning/monthly-plans/")
    assert visible_plans.status_code == 200
    assert [plan["employee"] for plan in visible_plans.json()] == [profile_a.pk]
    assert supervisor_client.get(f"/api/planning/tasks/{task_b}/").status_code == 404
    assert supervisor_client.get("/api/review/queue/").json() == []


@pytest.mark.django_db
def test_supervisor_added_tasks_are_attributed_and_weekly_limit_uses_effective_config():
    employee, profile = _employee("supervisor-add-employee")
    supervisor = _supervisor("supervisor-add-supervisor")
    today = timezone.localdate()
    assignment = SupervisorAssignment.objects.create(
        employee=profile,
        supervisor=supervisor,
        valid_from=today - timedelta(days=1),
    )
    month, week = _calendar()
    employee_client = APIClient()
    employee_client.force_authenticate(employee)
    _, weekly_plan_id = _create_plans(employee_client, month, week)
    EvaluationConfig.objects.create(
        effective_from=week.start_date,
        weekly_task_limit=1,
    )

    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)
    first = _create_task(supervisor_client, weekly_plan_id, "Supervisor-added task")
    assert Task.objects.get(pk=first).added_by == Task.AddedBy.SUPERVISOR
    second = supervisor_client.post(
        "/api/planning/tasks/",
        {"weekly_plan": weekly_plan_id, "description": "Over the limit", "completion_day": 2},
        format="json",
    )
    assert second.status_code == 400
    assert "limited to 1 tasks" in str(second.json())


@pytest.mark.django_db
def test_postponed_task_is_carried_forward_as_a_linked_task():
    employee, _ = _employee("carry-forward-employee")
    month, week = _calendar()
    client = APIClient()
    client.force_authenticate(employee)
    _, source_week_id = _create_plans(client, month, week)
    source_id = _create_task(client, source_week_id)
    postponed = client.patch(
        f"/api/planning/tasks/{source_id}/",
        {"submission_status": Task.SubmissionStatus.POSTPONED},
        format="json",
    )
    assert postponed.status_code == 200

    next_week = CalendarWeek.objects.create(
        bs_year=2083,
        week_number=2,
        start_date=week.start_date + timedelta(days=7),
        end_date=week.end_date + timedelta(days=7),
    )
    monthly_plan_id = postponed.json()["monthly_plan_id"]
    target_plan = client.post(
        "/api/planning/weekly-plans/",
        {"monthly_plan": monthly_plan_id, "calendar_week": next_week.pk},
        format="json",
    )
    assert target_plan.status_code == 201
    carried = client.post(
        f"/api/planning/tasks/{source_id}/carry-forward/",
        {"target_weekly_plan": target_plan.json()["id"]},
        format="json",
    )
    assert carried.status_code == 201
    assert carried.json()["carry_forward_from_id"] == source_id
    assert Task.objects.get(pk=carried.json()["id"]).carry_forward_from_id == source_id
