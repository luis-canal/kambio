from django.db.models.signals import post_migrate
from django.dispatch import receiver


@receiver(post_migrate)
def ensure_default_groups(sender, apps, using, **kwargs):
    if sender.label != "estoque":
        return

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")

    admin_group, _ = Group.objects.using(using).get_or_create(
        name="ADMINISTRADOR"
    )
    employee_group, _ = Group.objects.using(using).get_or_create(
        name="FUNCIONÁRIO"
    )

    admin_group.permissions.add(
        *Permission.objects.using(using).all()
    )

    employee_permissions = Permission.objects.using(using).filter(
        content_type__app_label="estoque",
        codename__in=(
            "view_marca",
            "add_marca",
            "change_marca",
            "view_modelo",
            "add_modelo",
            "change_modelo",
            "view_veiculo",
            "add_veiculo",
            "change_veiculo",
            "view_entradaestoque",
            "add_entradaestoque",
            "view_movimentacaoestoque",
            "view_inventory_analytics",
        ),
    )
    employee_group.permissions.add(*employee_permissions)
