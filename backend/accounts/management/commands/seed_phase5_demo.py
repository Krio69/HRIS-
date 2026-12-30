from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from leave.models import LeaveType


class Command(BaseCommand):
    help = "Seed only temporary Phase 5 leave types in an explicitly authorized development database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--allow-demo-data",
            action="store_true",
            help="Required explicit opt-in.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data is not allowed when DJANGO_DEBUG is disabled.")
        if not options["allow_demo_data"]:
            raise CommandError("Pass --allow-demo-data to confirm demo-data seeding.")
        if LeaveType._meta.db_table not in connection.introspection.table_names():
            raise CommandError(
                "Leave migrations have not been applied. Run migrations before demo seeding."
            )

        created = []
        for code, name in (
            ("annual", "Annual"),
            ("sick", "Sick"),
            ("casual", "Casual"),
            ("unpaid", "Unpaid"),
        ):
            _, was_created = LeaveType.objects.get_or_create(
                code=code,
                defaults={"name": name, "is_active": True},
            )
            if was_created:
                created.append(code)
        self.stdout.write(
            self.style.SUCCESS(
                f"Phase 5 demo leave types ready; created {len(created)}."
            )
        )
