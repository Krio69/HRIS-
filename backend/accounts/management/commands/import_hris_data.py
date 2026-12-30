import json
from collections import Counter
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor

from accounts.management.commands.export_hris_data import exported_models
from accounts.models import User


class Command(BaseCommand):
    help = (
        "Load an export_hris_data file into a new, fully migrated database. "
        "Without --apply everything is checked and then rolled back."
    )

    def add_arguments(self, parser):
        parser.add_argument("file", help="JSON file created by export_hris_data.")
        parser.add_argument("--apply", action="store_true", help="Keep the imported records.")

    def handle(self, *args, **options):
        source = Path(options["file"]).expanduser().resolve()
        try:
            expected = Counter(record["model"] for record in json.loads(source.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise CommandError("The file is not a readable HRIS export.") from error
        if not expected["accounts.user"]:
            raise CommandError("The file contains no user accounts.")

        executor = MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):
            raise CommandError("Run migrate on the target database first.")

        host = connection.settings_dict.get("HOST") or connection.settings_dict["NAME"]
        self.stdout.write(f"Target database: {connection.vendor} at {host}")

        with transaction.atomic():
            if User.objects.exists():
                raise CommandError("The target database already has accounts. Nothing was changed.")
            self._remove_migration_defaults()
            call_command("loaddata", str(source), verbosity=0)
            self._verify(expected)
            if not options["apply"]:
                transaction.set_rollback(True)

        if options["apply"]:
            self.stdout.write(self.style.SUCCESS("Import complete and verified."))
        else:
            self.stdout.write(self.style.WARNING("Check passed. Nothing was saved; add --apply to import."))

    @staticmethod
    def _remove_migration_defaults():
        """Clear the default roles and settings that migrations add; the file has its own.

        Safe only because the caller has confirmed that no accounts exist yet.
        """
        for model in exported_models():
            for field in model._meta.local_many_to_many:
                through = field.remote_field.through
                through._base_manager.all()._raw_delete(connection.alias)
            model._base_manager.all()._raw_delete(connection.alias)

    def _verify(self, expected):
        connection.check_constraints()
        problems = []
        for model in exported_models():
            label = model._meta.label_lower
            count, actual = expected[label], model._base_manager.count()
            self.stdout.write(f"  {label:<40} {count:>6} in file {actual:>6} in database")
            if actual != count:
                problems.append(label)
        if problems:
            raise CommandError(f"Record counts differ for: {', '.join(problems)}. Nothing was saved.")
