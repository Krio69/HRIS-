from datetime import datetime
from pathlib import Path

from django.apps import apps
from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers.json import DjangoJSONEncoder

# Recreated by migrations (types and permissions) or not worth keeping (sign-ins).
EXCLUDED = {"contenttypes.contenttype", "auth.permission", "sessions.session"}


class ExactJSONEncoder(DjangoJSONEncoder):
    """Keep microseconds, which Django's encoder drops and reminder keys depend on."""

    def default(self, value):
        return value.isoformat() if isinstance(value, datetime) else super().default(value)


def exported_models():
    ordered = serializers.sort_dependencies(
        [(config, None) for config in apps.get_app_configs()], allow_cycles=True
    )
    return [
        model
        for model in ordered
        if model._meta.managed and not model._meta.proxy and model._meta.label_lower not in EXCLUDED
    ]


class Command(BaseCommand):
    help = "Export all HRIS records, keeping their IDs, for import_hris_data. Changes nothing."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True, help="New JSON file. It will contain private data.")

    def handle(self, *args, **options):
        output = Path(options["output"]).expanduser().resolve()
        if output.exists():
            raise CommandError("Refusing to overwrite an existing file.")
        records = (
            record for model in exported_models() for record in model._base_manager.order_by("pk").iterator()
        )
        with output.open("x", encoding="utf-8") as stream:
            serializers.serialize(
                "json",
                records,
                use_natural_foreign_keys=True,
                indent=1,
                cls=ExactJSONEncoder,
                stream=stream,
            )
        self.stdout.write(self.style.SUCCESS(f"Exported to {output}. Keep this file private."))
