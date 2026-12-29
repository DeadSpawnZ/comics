"""Participants (Dealer) belong to a user, step 1 of 3: the owner, still nullable. The steps are separate
migrations because MySQL has no transactional DDL: if the data step (0128) fails, this one stays
applied and `migrate` can simply be run again."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("comics", "0126_french_language_and_country"),
    ]

    operations = [
        migrations.AddField(
            model_name="dealer",
            name="owner",
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL
            ),
        ),
    ]
