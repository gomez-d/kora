from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("nutrition", "0003_seed_nutrition_goals"),
    ]

    operations = [
        migrations.AlterField(
            model_name="nutritionalprofile",
            name="user_id",
            field=models.UUIDField(unique=True),
        ),
    ]
