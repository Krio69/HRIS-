from django.core.management.base import BaseCommand

from calendar_app.services import sync_calendar_2083


class Command(BaseCommand):
    help = "Create or correct BS 2083 in place. Holidays and linked records are kept."

    def handle(self, *args, **options):
        day_count = sync_calendar_2083()
        self.stdout.write(self.style.SUCCESS(f"BS 2083 is ready with {day_count} days."))
