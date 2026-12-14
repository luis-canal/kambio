import django_filters

from estoque.models import Modelo, Veiculo


class ModeloFilter(django_filters.FilterSet):
    marca = django_filters.NumberFilter(field_name="marca_id")

    class Meta:
        model = Modelo
        fields = ("marca",)


class VeiculoFilter(django_filters.FilterSet):
    marca = django_filters.NumberFilter(field_name="modelo__marca_id")
    preco_min = django_filters.NumberFilter(
        field_name="preco_anunciado", lookup_expr="gte"
    )
    preco_max = django_filters.NumberFilter(
        field_name="preco_anunciado", lookup_expr="lte"
    )

    class Meta:
        model = Veiculo
        fields = (
            "situacao",
            "modelo",
            "marca",
            "ano_fabricacao",
            "ano_modelo",
            "cor",
            "combustivel",
            "cambio",
        )
