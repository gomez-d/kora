from django.db import migrations


def create_restriction_types(apps, schema_editor):
    RestrictionType = apps.get_model("nutrition", "RestrictionType")

    restriction_types = [
        ("ALLERGY", "Alergias alimentarias"),
        ("UNAVAILABLE", "Alimentos no disponibles"),
        ("DISLIKE", "Alimentos que generan disgusto o rechazo"),
    ]

    for type_code, description in restriction_types:
        RestrictionType.objects.get_or_create(
            type=type_code,
            defaults={"description": description},
        )


def remove_restriction_types(apps, schema_editor):
    RestrictionType = apps.get_model("nutrition", "RestrictionType")

    RestrictionType.objects.filter(
        type__in=["ALLERGY", "UNAVAILABLE", "DISLIKE"]
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("nutrition", "0004_alter_nutritionalprofile_user_id"),
    ]

    operations = [
        migrations.RunPython(
            create_restriction_types,
            remove_restriction_types,
        ),
    ]
