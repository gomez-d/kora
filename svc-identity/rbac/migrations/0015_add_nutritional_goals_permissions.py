
from django.db import migrations


def create_nutritional_goals_permissions(apps, schema_editor):
    Permission = apps.get_model("rbac", "Permission")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")

    permissions = [
        {
            "name": "nutritional_goals.propose_self",
            "resource": "nutritional_goals",
            "action": "propose_self",
            "description": (
                "Generate a nutritional goal proposal "
                "for the authenticated user."
            ),
        },
        {
            "name": "nutritional_goals.create_self",
            "resource": "nutritional_goals",
            "action": "create_self",
            "description": (
                "Create a nutritional goal for "
                "the authenticated user."
            ),
        },
    ]

    for permission_data in permissions:
        permission, _ = Permission.objects.get_or_create(
            name=permission_data["name"],
            defaults={
                "resource": permission_data["resource"],
                "action": permission_data["action"],
                "description": permission_data["description"],
            },
        )

        for role_name in ["USER", "ADMIN"]:
            role = Role.objects.get(name=role_name)

            RolePermission.objects.get_or_create(
                role=role,
                permission=permission,
            )


def remove_nutritional_goals_permissions(apps, schema_editor):
    Permission = apps.get_model("rbac", "Permission")

    Permission.objects.filter(
        name__in=[
            "nutritional_goals.propose_self",
            "nutritional_goals.create_self",
        ]
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("rbac", "0014_add_nutritional_requirements_permission"),
    ]

    operations = [
        migrations.RunPython(
            create_nutritional_goals_permissions,
            remove_nutritional_goals_permissions,
        ),
    ]
