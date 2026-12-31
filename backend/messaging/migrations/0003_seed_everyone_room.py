from django.db import migrations


def create_room(apps, schema_editor):
    """Create the Everyone room and add every current account to it."""
    database = schema_editor.connection.alias
    room, _ = apps.get_model("messaging", "ChatRoom").objects.using(database).get_or_create(
        type="group", name="Everyone"
    )
    members = apps.get_model("messaging", "ChatRoomMember").objects.using(database)
    accounts = apps.get_model("accounts", "User").objects.using(database)
    active = accounts.filter(is_active=True, deleted_at__isnull=True)
    for user_id in active.values_list("pk", flat=True):
        members.get_or_create(room=room, user_id=user_id)


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0002_everyone_room"),
    ]

    operations = [
        migrations.RunPython(create_room, migrations.RunPython.noop),
    ]
