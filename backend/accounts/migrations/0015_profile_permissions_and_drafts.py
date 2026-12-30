from django.db import migrations


NEW_PERMISSIONS = {
    "profiles_view": "Can view employee profiles",
    "profiles_view_sensitive": "Can view PAN, bank and identification details",
    "profiles_review": "Can approve or request corrections to employee profiles",
    "profiles_manage_employment": "Can update employment information",
}


def grant_permissions(apps, schema_editor):
    """Create the new permissions and add them to the HR and Super User groups only."""
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    database = schema_editor.connection.alias
    # On a new database the content types may not exist yet.
    content_type, _ = ContentType.objects.using(database).get_or_create(app_label="accounts", model="user")
    permissions = [
        Permission.objects.using(database).get_or_create(
            content_type_id=content_type.pk, codename=codename, defaults={"name": name}
        )[0]
        for codename, name in NEW_PERMISSIONS.items()
    ]
    for group in Group.objects.using(database).filter(name__in=("HR Administrator", "Super User")):
        group.permissions.add(*permissions)


def mark_saved_details_as_draft(apps, schema_editor):
    """Details saved before review statuses existed are drafts, not unstarted profiles."""
    apps.get_model("accounts", "PersonalDetails").objects.using(
        schema_editor.connection.alias
    ).update(status="draft")


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0014_employee_profile_workflow"),
    ]

    operations = [
        migrations.RunPython(grant_permissions, migrations.RunPython.noop),
        migrations.RunPython(mark_saved_details_as_draft, migrations.RunPython.noop),
    ]
