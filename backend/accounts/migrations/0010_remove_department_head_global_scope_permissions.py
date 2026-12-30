from django.db import migrations


PERMISSION_CODENAMES = (
    "attendance_view_all",
    "reports_view_all",
)


def _update_department_head_permissions(apps, schema_editor, *, remove):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    database = schema_editor.connection.alias

    group = Group.objects.using(database).filter(name="Department Head").first()
    if group is None:
        return

    permissions = Permission.objects.using(database).filter(
        content_type__app_label="accounts",
        content_type__model="user",
        codename__in=PERMISSION_CODENAMES,
    )
    if remove:
        group.permissions.remove(*permissions)
    else:
        group.permissions.add(*permissions)


def remove_department_head_global_scope_permissions(apps, schema_editor):
    _update_department_head_permissions(apps, schema_editor, remove=True)


def restore_department_head_global_scope_permissions(apps, schema_editor):
    _update_department_head_permissions(apps, schema_editor, remove=False)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0009_alter_user_options"),
    ]

    operations = [
        migrations.RunPython(
            remove_department_head_global_scope_permissions,
            restore_department_head_global_scope_permissions,
        ),
    ]
