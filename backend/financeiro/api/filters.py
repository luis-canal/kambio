import django_filters

from financeiro.models import (
    CategoriaFinanceira,
    MovimentacaoCaixa,
    TituloFinanceiro,
)


class TituloFinanceiroFilter(django_filters.FilterSet):
    competencia_de = django_filters.DateFilter(
        field_name="data_competencia", lookup_expr="gte"
    )
    competencia_ate = django_filters.DateFilter(
        field_name="data_competencia", lookup_expr="lte"
    )
    vencimento_de = django_filters.DateFilter(
        field_name="parcelas__data_vencimento", lookup_expr="gte", distinct=True
    )
    vencimento_ate = django_filters.DateFilter(
        field_name="parcelas__data_vencimento", lookup_expr="lte", distinct=True
    )
    categoria = django_filters.ModelChoiceFilter(
        queryset=CategoriaFinanceira.objects.all()
    )

    class Meta:
        model = TituloFinanceiro
        fields = ("natureza", "categoria", "cliente", "veiculo")


class MovimentacaoCaixaFilter(django_filters.FilterSet):
    data_de = django_filters.DateFilter(field_name="data", lookup_expr="gte")
    data_ate = django_filters.DateFilter(field_name="data", lookup_expr="lte")

    class Meta:
        model = MovimentacaoCaixa
        fields = ("tipo", "conta", "transferencia")
