from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("academy", "0010_alter_room_name_room_unique_room_per_branch")]

    operations = [
        migrations.AddField(
            model_name="schedule",
            name="excluded_dates",
            field=models.JSONField(blank=True, default=list, editable=False),
        ),
    ]
