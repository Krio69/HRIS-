from pathlib import Path

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
class Command(BaseCommand):
    help = "Create a Django-safe JSON database backup without dumping secrets or credentials."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            required=True,
            help="Output JSON file path.",
        )
        parser.add_argument(
            "--app",
            action="append",
            dest="apps",
            default=[],
            help="Optional app label; may be repeated.",
        )

    def handle(self, *args, **options):
        output = Path(options["output"]).expanduser().resolve()
        if output.exists():
            raise CommandError("Refusing to overwrite an existing backup file.")
        output.parent.mkdir(parents=True, exist_ok=True)

        models = []
        from django.apps import apps

        if options["apps"]:
            for app_label in options["apps"]:
                app_config = apps.get_app_config(app_label)
                models.extend(app_config.get_models())
        else:
            for app_config in apps.get_app_configs():
                if app_config.name.startswith("django."):
                    continue
                models.extend(app_config.get_models())

        data = serializers.serialize(
            "json",
            (obj for model in models for obj in model._default_manager.using("default").all()),
            indent=2,
            use_natural_foreign_keys=True,
            use_natural_primary_keys=True,
        )
        output.write_text(data, encoding="utf-8")
        self.stdout.write(
            self.style.SUCCESS(
                f"Database backup written to {output}. Test restore it in a separate database."
            )
        )
