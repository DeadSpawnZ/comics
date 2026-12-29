"""Participants (Dealer) belong to a user, step 3 of 3: the owner is required and the name is unique per
owner instead of globally. The only operation that can fail (a participant without owner) goes first,
and so does the only one that can fail when reversing (two owners with the same participant name)."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("comics", "0128_assign_dealer_owner"),
    ]

    operations = [
        migrations.AlterField(
            model_name="dealer",
            name="owner",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddConstraint(
            model_name="dealer",
            constraint=models.UniqueConstraint(fields=("owner", "name"), name="unique_dealer_owner_name"),
        ),
        migrations.AlterField(
            model_name="dealer",
            name="name",
            field=models.CharField(max_length=100),
        ),
    ]
