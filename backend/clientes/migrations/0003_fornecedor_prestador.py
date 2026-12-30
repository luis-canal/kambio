from django.db import migrations


def criar_perfil_fornecedor(apps, schema_editor):
    PerfilRelacionamento = apps.get_model(
        "clientes", "PerfilRelacionamento"
    )
    PerfilRelacionamento.objects.using(schema_editor.connection.alias).get_or_create(
        nome="Fornecedor/prestador",
        defaults={
            "descricao": "Fornecedor de produtos ou prestador de serviços.",
            "ativo": True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("clientes", "0002_cadastros_iniciais"),
    ]

    operations = [
        migrations.RunPython(
            criar_perfil_fornecedor,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
