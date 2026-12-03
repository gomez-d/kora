from django.db import migrations


GOALS = [
    (
        "WEIGHT_LOSS",
        "Pérdida de peso",
    ),
    (
        "WEIGHT_MAINTENANCE",
        "Mantenimiento de peso",
    ),
    (
        "WEIGHT_GAIN",
        "Aumento de peso",
    ),
    (
        "HEALTHY_EATING",
        "Alimentación saludable",
    ),
]


def create_goals(apps, schema_editor):
    Goal = apps.get_model("nutrition", "Goal")

    for name, description in GOALS:
        Goal.objects.using(schema_editor.connection.alias).get_or_create(
            name=name,
            defaults={"description": description},
        )


def reverse_goals(apps, schema_editor):
    Goal = apps.get_model("nutrition", "Goal")

    Goal.objects.using(schema_editor.connection.alias).filter(
        name__in=[
            "WEIGHT_LOSS",
            "WEIGHT_GAIN",
            "HEALTHY_EATING",
        ]
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("nutrition", "0002_remove_nutritionalprofile_date_of_birth_and_more"),
    ]

    operations = [
        migrations.RunPython(create_goals, reverse_goals),
    ]
