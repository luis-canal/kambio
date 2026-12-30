from django.db.models.signals import post_migrate
from django.dispatch import receiver


@receiver(post_migrate)
def ensure_default_groups(sender, apps, using, **kwargs):
    if sender.label != "financeiro":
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
    finance_permissions = Permission.objects.using(using).filter(
        content_type__app_label="financeiro",
        codename__in=(
            "view_categoriafinanceira",
            "add_categoriafinanceira",
            "change_categoriafinanceira",
            "view_titulofinanceiro",
            "add_titulofinanceiro",
            "change_titulofinanceiro",
            "view_contafinanceira",
            "add_contafinanceira",
            "change_contafinanceira",
            "view_movimentacaocaixa",
            "add_movimentacaocaixa",
            "view_transferenciaconta",
            "add_transferenciaconta",
            "view_fechamentofinanceiro",
            "add_fechamentofinanceiro",
            "change_fechamentofinanceiro",
            "view_anexofinanceiro",
            "add_anexofinanceiro",
            "view_analise_financeira",
        ),
    )
    customer_permissions = Permission.objects.using(using).filter(
        content_type__app_label="clientes",
        codename__in=(
            "view_perfilrelacionamento",
            "view_origemcontato",
            "view_tipointeracao",
            "view_cliente",
            "add_cliente",
            "change_cliente",
            "view_contatocliente",
            "add_contatocliente",
            "change_contatocliente",
            "delete_contatocliente",
            "view_enderecocliente",
            "add_enderecocliente",
            "change_enderecocliente",
            "delete_enderecocliente",
            "view_vinculoperfilcliente",
            "add_vinculoperfilcliente",
            "change_vinculoperfilcliente",
            "delete_vinculoperfilcliente",
            "view_interacaocliente",
            "add_interacaocliente",
            "change_interacaocliente",
        ),
    )
    employee_group.permissions.add(
        *employee_permissions,
        *customer_permissions,
        *finance_permissions,
    )
