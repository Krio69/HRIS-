from django.db import migrations


def copy_planning_config(apps, schema_editor):
    database = schema_editor.connection.alias
    PlanningConfiguration = apps.get_model("planning", "PlanningConfiguration")
    EvaluationConfig = apps.get_model("evaluation", "EvaluationConfig")
    for old_config in PlanningConfiguration.objects.using(database).all().iterator():
        EvaluationConfig.objects.using(database).update_or_create(
            effective_from=old_config.effective_from,
            defaults={"weekly_task_limit": old_config.weekly_task_limit},
        )

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    group = Group.objects.using(database).filter(name="HR Administrator").first()
    if group:
        permissions = Permission.objects.using(database).filter(
            content_type__app_label="accounts",
            codename__in=("evaluations_view_all", "evaluations_unlock"),
        )
        through = Group.permissions.through
        through.objects.using(database).bulk_create(
            [
                through(group_id=group.pk, permission_id=permission.pk)
                for permission in permissions
            ],
            ignore_conflicts=True,
        )


def restore_planning_config(apps, schema_editor):
    database = schema_editor.connection.alias
    PlanningConfiguration = apps.get_model("planning", "PlanningConfiguration")
    EvaluationConfig = apps.get_model("evaluation", "EvaluationConfig")
    for config in EvaluationConfig.objects.using(database).all().iterator():
        PlanningConfiguration.objects.using(database).update_or_create(
            effective_from=config.effective_from,
            defaults={"weekly_task_limit": config.weekly_task_limit},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_passwordresetotp_and_more"),
        ("evaluation", "0001_initial"),
        ("planning", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(copy_planning_config, restore_planning_config),
    ]
