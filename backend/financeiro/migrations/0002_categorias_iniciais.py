from django.db import migrations


def criar_categorias_iniciais(apps, schema_editor):
    CategoriaFinanceira = apps.get_model(
        "financeiro", "CategoriaFinanceira"
    )
    banco = schema_editor.connection.alias
    despesas = {
        "Aquisição de veículos": (),
        "Peças": ("Pneus", "Baterias", "Peças automotivas"),
        "Serviços": ("Mecânica", "Pintura", "Higienização"),
        "Documentação": (),
        "Transporte": (),
        "Despesas fixas": ("Aluguel", "Água", "Energia", "Internet"),
        "Despesas administrativas": (),
        "Comissões": (),
    }
    receitas = {
        "Venda de veículos": (),
        "Serviços": (),
        "Outras receitas": (),
    }

    for natureza, grupos in (
        ("despesa", despesas),
        ("receita", receitas),
    ):
        for nome, subcategorias in grupos.items():
            categoria, _ = CategoriaFinanceira.objects.using(banco).get_or_create(
                nome=nome,
                natureza=natureza,
                categoria_pai=None,
                defaults={"ativa": True},
            )
            for subcategoria in subcategorias:
                CategoriaFinanceira.objects.using(banco).get_or_create(
                    nome=subcategoria,
                    natureza=natureza,
                    categoria_pai=categoria,
                    defaults={"ativa": True},
                )


class Migration(migrations.Migration):
    dependencies = [
        ("financeiro", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            criar_categorias_iniciais,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
