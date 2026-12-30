from datetime import datetime, timezone

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from accounts.models import EmployeeProfile, User
from accounts.tests.factories import create_test_user
from audit.models import AuditEvent
from audit.services import record_event

pytestmark = pytest.mark.django_db


def _clear_accounts():
    AuditEvent.objects.all()._raw_delete(connection.alias)
    EmployeeProfile.objects.all().delete()
    User.objects.all().delete()


def test_export_and_import_keep_ids_roles_and_unicode(tmp_path):
    joined = datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=timezone.utc)
    user = create_test_user(first_name="आशा", date_joined=joined)
    profile = EmployeeProfile.objects.create(user=user)
    user.groups.add(Group.objects.get(name="HR Administrator"))
    record_event(actor=user, action="test.event", subject=user)
    export = tmp_path / "hris-export.json"
    call_command("export_hris_data", output=str(export))
    with pytest.raises(CommandError, match="overwrite"):
        call_command("export_hris_data", output=str(export))
    with pytest.raises(CommandError, match="already has accounts"):
        call_command("import_hris_data", str(export), apply=True)

    _clear_accounts()
    call_command("import_hris_data", str(export))
    assert not User.objects.exists()

    call_command("import_hris_data", str(export), apply=True)
    restored = User.objects.get(pk=user.pk)
    assert (restored.first_name, restored.employee_profile.pk) == ("आशा", profile.pk)
    assert restored.date_joined == joined
    assert restored.has_perm("accounts.profiles_review")
    assert AuditEvent.objects.get(action="test.event").object_id == str(user.pk)
    # New records must not collide with imported IDs.
    assert create_test_user().pk > user.pk
