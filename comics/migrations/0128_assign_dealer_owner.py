"""Participants (Dealer) belong to a user, step 2 of 3: every existing participant was registered by
DeadSpawnZ, so it becomes theirs. Without participants (a new or test database) there is nothing to do.
Reversing does nothing: 0127 drops the column."""

from django.apps.registry import Apps
from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor

OWNER_USERNAME = "DeadSpawnZ"


def assign_owner(apps: Apps, schema_editor: BaseDatabaseSchemaEditor) -> None:
    db = schema_editor.connection.alias
    dealers = apps.get_model("comics", "Dealer").objects.using(db).filter(owner__isnull=True)
    if not dealers.exists():
        return
    owner = apps.get_model("auth", "User").objects.using(db).filter(username=OWNER_USERNAME).first()
    if owner is None:
        raise RuntimeError(
            f'Cannot assign an owner to the existing participants: there is no user "{OWNER_USERNAME}". '
            "Nothing was changed; create the user and run migrate again."
        )
    dealers.update(owner=owner)


class Migration(migrations.Migration):
    dependencies = [
        ("comics", "0127_dealer_owner"),
    ]

    operations = [
        migrations.RunPython(assign_owner, migrations.RunPython.noop),
    ]
