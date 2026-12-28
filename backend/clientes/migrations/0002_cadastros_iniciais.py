from django.db import migrations


def criar_cadastros_iniciais(apps, schema_editor):
    PerfilRelacionamento = apps.get_model("clientes", "PerfilRelacionamento")
    OrigemContato = apps.get_model("clientes", "OrigemContato")
    TipoInteracao = apps.get_model("clientes", "TipoInteracao")

    perfis = (
        (
            "Interessado",
            "Demonstrou interesse em comprar um veículo.",
        ),
        ("Comprador", "Já realizou uma compra."),
        ("Vendedor", "Ofereceu um veículo para a revenda."),
        ("Consignante", "Deixou um veículo em consignação."),
    )
    origens = (
        "Indicação",
        "Instagram",
        "Facebook",
        "WhatsApp",
        "Marketplace",
        "Passou pela loja",
        "Cliente antigo",
        "Outros",
    )
    tipos_interacao = (
        "Ligação",
        "WhatsApp",
        "Visita",
        "E-mail",
        "Outro",
    )

    for nome, descricao in perfis:
        PerfilRelacionamento.objects.get_or_create(
            nome=nome,
            defaults={"descricao": descricao, "ativo": True},
        )
    for nome in origens:
        OrigemContato.objects.get_or_create(nome=nome, defaults={"ativo": True})
    for nome in tipos_interacao:
        TipoInteracao.objects.get_or_create(nome=nome, defaults={"ativo": True})


class Migration(migrations.Migration):

    dependencies = [
        ("clientes", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            criar_cadastros_iniciais,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
