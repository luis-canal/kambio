from .models import EntradaEstoque


def entradas_estoque(*, abertas=None):
    queryset = EntradaEstoque.objects.select_related(
        "veiculo__modelo__marca"
    )
    if abertas is not None:
        queryset = queryset.filter(encerrada=not abertas)
    return queryset
