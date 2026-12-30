import io
import json
from datetime import date, datetime, timezone as datetime_timezone

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail import EmailMessage
from django.core.management import call_command
from django.test import Client, override_settings

from accounts.models import EmployeeProfile
from calendar_app.models import CalendarDay, CalendarMonth, CalendarWeek
from notifications.email_backend import RedactedConsoleEmailBackend
from notifications.models import Notification, NotificationPreference
from notifications.services import send_notification_email
from organisation.models import SupervisorAssignment
from planning.models import MonthlyPlan, Task, WeeklyPlan

User = get_user_model()


@pytest.mark.django_db
def test_console_backend_redacts_email_addresses_subject_and_body():
    stream = io.StringIO()
    backend = RedactedConsoleEmailBackend(stream=stream)
    message = EmailMessage(
        subject="Verification code 123456",
        body="https://example.test/verify?token=private-token",
        from_email="sender@example.test",
        to=["employee@example.test"],
    )

    assert backend.send_messages([message]) == 1
    output = stream.getvalue()
    assert "content redacted" in output
    assert "123456" not in output
    assert "private-token" not in output
    assert "employee@example.test" not in output
    assert "sender@example.test" not in output


@pytest.mark.django_db
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
def test_notification_email_requires_verified_address_and_respects_preferences():
    user = User.objects.create_user(
        email="employee@example.test",
        password="test-password-123",
    )
    notice = Notification.objects.create(
        recipient=user,
        event=Notification.Event.REVIEW_DONE,
        email_category=Notification.EmailCategory.TASK_REVIEWS,
        message="A review is complete.",
    )

    assert not send_notification_email(notice.pk)
    assert len(mail.outbox) == 0

    user.email_verified = True
    user.save(update_fields=["email_verified"])
    NotificationPreference.objects.create(user=user, task_reviews=False)
    assert not send_notification_email(notice.pk)
    assert len(mail.outbox) == 0

    preferences = user.notification_preferences
    preferences.task_reviews = True
    preferences.save(update_fields=["task_reviews"])
    assert send_notification_email(notice.pk)
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [user.email]
    assert mail.outbox[0].body == "A review is complete."


@pytest.mark.django_db
def test_notification_preferences_are_private_and_audited():
    user = User.objects.create_user(
        email="employee@example.test",
        password="test-password-123",
        must_change_password=False,
    )
    other_user = User.objects.create_user(
        email="other@example.test",
        password="test-password-123",
        must_change_password=False,
    )
    client = Client()
    client.force_login(user)

    response = client.get("/api/notifications/preferences/")
    assert response.status_code == 200
    assert response.json()["task_reviews"] is True

    response = client.patch(
        "/api/notifications/preferences/",
        data=json.dumps({"task_reviews": False, "leave_updates": False}),
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["task_reviews"] is False
    assert response.json()["leave_updates"] is False
    assert not NotificationPreference.objects.filter(user=other_user).exists()
    assert user.audit_events.filter(
        action="notifications.preferences_changed"
    ).count() == 1


def _employee(email: str) -> tuple[User, EmployeeProfile]:
    user = User.objects.create_user(email=email, password="test-password-123")
    return user, EmployeeProfile.objects.create(user=user)


@pytest.mark.django_db
def test_review_reminder_command_is_scoped_and_idempotent():
    employee_user, employee = _employee("employee@example.test")
    supervisor = User.objects.create_user(
        email="supervisor@example.test",
        password="test-password-123",
    )
    current_date = date(2026, 6, 8)
    month = CalendarMonth.objects.create(
        bs_year=2083,
        month_number=1,
        name="Baisakh",
        ad_start=date(2026, 4, 14),
        ad_end=date(2026, 5, 14),
    )
    week = CalendarWeek.objects.create(
        bs_year=2083,
        week_number=1,
        start_date=date(2026, 4, 14),
        end_date=date(2026, 4, 20),
    )
    monthly_plan = MonthlyPlan.objects.create(
        employee=employee,
        calendar_month=month,
    )
    weekly_plan = WeeklyPlan.objects.create(
        monthly_plan=monthly_plan,
        calendar_week=week,
    )
    task = Task.objects.create(
        weekly_plan=weekly_plan,
        description="Submit monthly report",
        completion_day=1,
        added_by=Task.AddedBy.EMPLOYEE,
        created_by=employee_user,
        submitted_revision=1,
        submitted_at=datetime(2026, 6, 6, 8, tzinfo=datetime_timezone.utc),
        submission_status=Task.SubmissionStatus.YES,
    )
    SupervisorAssignment.objects.create(
        employee=employee,
        supervisor=supervisor,
        valid_from=date(2026, 6, 1),
    )

    call_command("send_phase5_reminders", date=current_date.isoformat())
    call_command("send_phase5_reminders", date=current_date.isoformat())

    reminders = Notification.objects.filter(
        recipient=supervisor,
        task=task,
        event=Notification.Event.REVIEW_REMINDER,
    )
    assert reminders.count() == 1
    assert reminders.get().target_url == "/team-work"


@pytest.mark.django_db
def test_attendance_reminder_only_targets_hr_and_deduplicates():
    employee_user, _ = _employee("employee@example.test")
    hr_admin = User.objects.create_superuser(
        username="hr@example.test",
        email="hr@example.test",
        password="test-password-123",
    )
    previous_month = CalendarMonth.objects.create(
        bs_year=2083,
        month_number=1,
        name="Baisakh",
        ad_start=date(2026, 4, 14),
        ad_end=date(2026, 5, 14),
    )
    current_month = CalendarMonth.objects.create(
        bs_year=2083,
        month_number=2,
        name="Jestha",
        ad_start=date(2026, 5, 15),
        ad_end=date(2026, 6, 14),
    )
    CalendarDay.objects.create(
        ad_date=date(2026, 6, 7),
        bs_year=2083,
        bs_month=current_month,
        bs_day=7,
        weekday=0,
    )

    call_command("send_phase5_reminders", date="2026-06-07")
    call_command("send_phase5_reminders", date="2026-06-07")

    reminders = Notification.objects.filter(
        recipient=hr_admin,
        event=Notification.Event.ATTENDANCE_REMINDER,
    )
    assert reminders.count() == 1
    assert reminders.get().message == (
        f"Attendance has not been recorded for {employee_user.username} "
        f"for {previous_month.name} {previous_month.bs_year}."
    )
