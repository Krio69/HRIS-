import pytest
from pathlib import Path
from django.conf import settings
from django.core.management import call_command
from django.db import connections

from organisation.models import Department


@pytest.mark.django_db(databases=["default", "phase5_restore_test"])
def test_backup_json_can_restore_to_separate_test_database(tmp_path):
    Department.objects.create(name="Test Department")
    backup_file = tmp_path / "hris-backup.json"
    call_command(
        "backup_database",
        output=str(backup_file),
        app=["organisation"],
    )
    assert backup_file.exists()
    assert '"name": "Test Department"' in backup_file.read_text(encoding="utf-8")

    alias = "phase5_restore_test"
    try:
        call_command("migrate", database=alias, interactive=False, verbosity=0)
        call_command("loaddata", str(backup_file), database=alias, verbosity=0)
        restored_count = Department.objects.using(alias).filter(
            name="Test Department"
        ).count()
        assert restored_count == 1
    finally:
        connection = connections[alias]
        connection.close()
        database_name = Path(settings.DATABASES[alias]["NAME"])
        if database_name.exists():
            database_name.unlink()


@pytest.mark.django_db
def test_demo_seed_refuses_production_mode():
    from django.core.management.base import CommandError

    original_debug = settings.DEBUG
    try:
        settings.DEBUG = False
        with pytest.raises(CommandError, match="not allowed"):
            call_command("seed_phase5_demo", allow_demo_data=True)
    finally:
        settings.DEBUG = original_debug
