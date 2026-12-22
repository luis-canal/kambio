import django_filters

from estoque.models import EntradaEstoque, Modelo, Veiculo


class ModeloFilter(django_filters.FilterSet):
    marca = django_filters.NumberFilter(field_name="marca_id")

    class Meta:
        model = Modelo
        fields = ("marca",)


class VeiculoFilter(django_filters.FilterSet):
    marca = django_filters.NumberFilter(field_name="modelo__marca_id")
    codigo_interno = django_filters.UUIDFilter(field_name="codigo_interno")
    situacao = django_filters.ChoiceFilter(
        choices=EntradaEstoque.Situacao.choices,
        method="filtrar_situacao_atual",
    )
    preco_min = django_filters.NumberFilter(method="filtrar_preco_minimo")
    preco_max = django_filters.NumberFilter(method="filtrar_preco_maximo")

    class Meta:
        model = Veiculo
        fields = (
            "tipo",
            "modelo",
            "marca",
            "ano_fabricacao",
            "ano_modelo",
            "cor",
            "combustivel",
            "cambio",
        )

    def filtrar_situacao_atual(self, queryset, name, value):
        return queryset.filter(
            entradas_estoque__encerrada=False,
            entradas_estoque__situacao=value,
        )

    def filtrar_preco_minimo(self, queryset, name, value):
        return queryset.filter(
            entradas_estoque__encerrada=False,
            entradas_estoque__preco_anunciado__gte=value,
        )

    def filtrar_preco_maximo(self, queryset, name, value):
        return queryset.filter(
            entradas_estoque__encerrada=False,
            entradas_estoque__preco_anunciado__lte=value,
        )


class EntradaEstoqueFilter(django_filters.FilterSet):
    marca = django_filters.NumberFilter(field_name="veiculo__modelo__marca_id")
    modelo = django_filters.NumberFilter(field_name="veiculo__modelo_id")
    tipo = django_filters.CharFilter(field_name="veiculo__tipo")
    codigo_interno = django_filters.UUIDFilter(
        field_name="veiculo__codigo_interno"
    )

    class Meta:
        model = EntradaEstoque
        fields = ("situacao", "encerrada", "veiculo", "origem")
