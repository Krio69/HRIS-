from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import EmployeeProfile
from accounts.tests.factories import create_test_user
from attendance.models import AttendanceRecord
from audit.models import AuditEvent
from leave.models import LeaveApplication, LeaveDecision, LeaveType
from notifications.models import Notification
from organisation.models import SupervisorAssignment


def _employee():
    user = create_test_user(must_change_password=False)
    user.groups.add(Group.objects.get(name="Employee"))
    profile = EmployeeProfile.objects.create(user=user)
    return user, profile


def _supervisor():
    user = create_test_user(must_change_password=False)
    user.groups.add(Group.objects.get(name="Supervisor"))
    return user


def _leave_request(client, *, start_date="2027-01-05", end_date="2027-01-06"):
    return client.post(
        "/api/leave/requests/",
        {
            "leave_type_id": LeaveType.objects.get(code="annual").pk,
            "start_date": start_date,
            "end_date": end_date,
            "reason": "Personal leave",
        },
        format="json",
    )


@pytest.mark.django_db
def test_employee_can_submit_and_cancel_pending_request_without_deleting_history():
    employee, _ = _employee()
    client = APIClient()
    client.force_authenticate(employee)

    created = _leave_request(client)
    assert created.status_code == 201
    application_id = created.json()["id"]
    assert created.json()["status"] == LeaveApplication.Status.PENDING

    overlapping = _leave_request(client, start_date="2027-01-06", end_date="2027-01-08")
    assert overlapping.status_code == 400
    assert "overlaps" in str(overlapping.json()["detail"])

    cancelled = client.post(
        f"/api/leave/requests/{application_id}/cancel/",
        {},
        format="json",
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == LeaveApplication.Status.CANCELLED
    assert employee.audit_events.filter(action="leave.request_cancelled").exists()

    after_cancellation = _leave_request(client)
    assert after_cancellation.status_code == 201
    assert LeaveApplication.objects.filter(employee__user=employee).count() == 2


@pytest.mark.django_db
def test_rejection_requires_reason_and_employee_can_read_reason_and_history():
    employee, profile = _employee()
    supervisor = _supervisor()
    SupervisorAssignment.objects.create(
        employee=profile,
        supervisor=supervisor,
        valid_from=date.today() - timedelta(days=1),
    )
    employee_client = APIClient()
    employee_client.force_authenticate(employee)
    created = _leave_request(employee_client)
    request_id = created.json()["id"]

    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)
    rejected_without_reason = supervisor_client.post(
        f"/api/leave/requests/{request_id}/decision/",
        {"decision": LeaveDecision.Decision.REJECTED},
        format="json",
    )
    assert rejected_without_reason.status_code == 400
    assert LeaveDecision.objects.filter(application_id=request_id).count() == 0

    rejected = supervisor_client.post(
        f"/api/leave/requests/{request_id}/decision/",
        {
            "decision": LeaveDecision.Decision.REJECTED,
            "reason": "Please coordinate coverage before taking these dates.",
        },
        format="json",
    )
    assert rejected.status_code == 200
    assert rejected.json()["decision_reason"] == (
        "Please coordinate coverage before taking these dates."
    )
    assert rejected.json()["decisions"][0]["reason"] == (
        "Please coordinate coverage before taking these dates."
    )
    assert supervisor.audit_events.filter(action="leave.request_rejected").exists()
    assert Notification.objects.filter(
        recipient=employee,
        event=Notification.Event.LEAVE_DECIDED,
    ).exists()

    employee_detail = employee_client.get(f"/api/leave/requests/{request_id}/")
    assert employee_detail.status_code == 200
    assert employee_detail.json()["decision_reason"] == rejected.json()["decision_reason"]
    retried = _leave_request(employee_client)
    assert retried.status_code == 201

    with pytest.raises(ValidationError, match="append-only"):
        decision = LeaveDecision.objects.get(application_id=request_id)
        decision.reason = "changed"
        decision.save()


@pytest.mark.django_db
def test_supervisor_only_lists_and_decides_currently_assigned_employees():
    assigned_user, assigned_profile = _employee()
    unassigned_user, _ = _employee()
    supervisor = _supervisor()
    SupervisorAssignment.objects.create(
        employee=assigned_profile,
        supervisor=supervisor,
        valid_from=date.today() - timedelta(days=2),
    )
    employee_client = APIClient()
    employee_client.force_authenticate(assigned_user)
    assigned_request = _leave_request(employee_client)
    employee_client.force_authenticate(unassigned_user)
    unassigned_request = _leave_request(
        employee_client,
        start_date="2027-02-05",
        end_date="2027-02-06",
    )

    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)
    response = supervisor_client.get("/api/leave/requests/")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [assigned_request.json()["id"]]
    assigned_client = APIClient()
    assigned_client.force_authenticate(assigned_user)
    assert assigned_client.get(
        f"/api/leave/requests/{unassigned_request.json()['id']}/"
    ).status_code == 404
    assert supervisor_client.get(
        f"/api/leave/requests/{unassigned_request.json()['id']}/"
    ).status_code == 404
    assert supervisor_client.post(
        f"/api/leave/requests/{unassigned_request.json()['id']}/decision/",
        {"decision": LeaveDecision.Decision.APPROVED},
        format="json",
    ).status_code == 404


@pytest.mark.django_db
def test_hr_can_review_all_and_approved_leave_blocks_overlap():
    employee, profile = _employee()
    hr_admin = create_test_user(must_change_password=False)
    hr_admin.groups.add(Group.objects.get(name="HR Administrator"))
    employee_client = APIClient()
    employee_client.force_authenticate(employee)
    created = _leave_request(employee_client)

    hr_client = APIClient()
    hr_client.force_authenticate(hr_admin)
    approved = hr_client.post(
        f"/api/leave/requests/{created.json()['id']}/decision/",
        {"decision": LeaveDecision.Decision.APPROVED},
        format="json",
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == LeaveApplication.Status.APPROVED
    assert hr_admin.audit_events.filter(action="leave.request_approved").exists()
    assert not AttendanceRecord.objects.filter(employee=profile).exists()

    overlap = _leave_request(
        employee_client,
        start_date="2027-01-06",
        end_date="2027-01-09",
    )
    assert overlap.status_code == 400
    assert AuditEvent.objects.filter(
        action="leave.request_approved",
        object_id=str(created.json()["id"]),
    ).exists()


@pytest.mark.django_db
def test_leave_types_are_seeded_and_cannot_be_deleted():
    assert set(LeaveType.objects.values_list("code", flat=True)) == {
        "annual",
        "sick",
        "casual",
        "unpaid",
    }
    with pytest.raises(ValidationError, match="deactivate"):
        LeaveType.objects.get(code="annual").delete()


@pytest.mark.django_db
def test_unassigned_supervisor_sees_no_requests():
    employee, _ = _employee()
    supervisor = _supervisor()
    client = APIClient()
    client.force_authenticate(employee)
    assert _leave_request(client).status_code == 201

    supervisor_client = APIClient()
    supervisor_client.force_authenticate(supervisor)
    response = supervisor_client.get("/api/leave/requests/")
    assert response.status_code == 200
    assert response.json() == []
