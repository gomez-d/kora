from django.db import migrations


def create_nutritional_requirements_permission(apps, schema_editor):
    Permission = apps.get_model("rbac", "Permission")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")

    permission, _ = Permission.objects.get_or_create(
        name="nutritional_requirements.read_self",
        defaults={
            "resource": "nutritional_requirements",
            "action": "read_self",
            "description": (
                "Read the authenticated user's calculated "
                "nutritional energy requirements."
            ),
        },
    )

    for role_name in ["USER", "ADMIN"]:
        role = Role.objects.get(name=role_name)

        RolePermission.objects.get_or_create(
            role=role,
            permission=permission,
        )


def remove_nutritional_requirements_permission(apps, schema_editor):
    Permission = apps.get_model("rbac", "Permission")

    Permission.objects.filter(
        name="nutritional_requirements.read_self"
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("rbac", "0013_add_food_recognition_permission"),
    ]

    operations = [
        migrations.RunPython(
            create_nutritional_requirements_permission,
            remove_nutritional_requirements_permission,
        ),
    ]
