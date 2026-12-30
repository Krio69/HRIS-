import pytest
from django.db import IntegrityError, transaction

from accounts.models import EmployeeProfile, User
from accounts.tests.factories import create_test_user
from organisation.models import SupervisorAssignment


@pytest.mark.django_db
def test_database_allows_only_one_open_assignment_per_employee():
    employee = create_test_user(username="employee", password="test-password-123")
    supervisor_one = create_test_user(
        username="supervisor-one",
        password="test-password-123",
        role=User.Role.SUPERVISOR,
    )
    supervisor_two = create_test_user(
        username="supervisor-two",
        password="test-password-123",
        role=User.Role.SUPERVISOR,
    )
    profile = EmployeeProfile.objects.create(user=employee)
    SupervisorAssignment.objects.create(
        employee=profile,
        supervisor=supervisor_one,
        valid_from="2026-01-01",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        SupervisorAssignment.objects.create(
            employee=profile,
            supervisor=supervisor_two,
            valid_from="2026-02-01",
        )
