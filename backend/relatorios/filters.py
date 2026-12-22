from uuid import UUID

import django_filters
from django.db.models import Q

from estoque.models import EntradaEstoque


ESTOQUE_ATUAL_SITUACOES = (
    EntradaEstoque.Situacao.EM_PREPARACAO,
    EntradaEstoque.Situacao.DISPONIVEL,
    EntradaEstoque.Situacao.RESERVADO,
)
TODAS_SITUACOES = tuple(
    choice for choice, _ in EntradaEstoque.Situacao.choices
)


class EntradaEstoqueRelatorioFilter(django_filters.FilterSet):
    situacao = django_filters.MultipleChoiceFilter(
        choices=EntradaEstoque.Situacao.choices
    )
    busca = django_filters.CharFilter(method="filtrar_veiculo")
    ano_min = django_filters.NumberFilter(
        field_name="veiculo__ano_modelo", lookup_expr="gte"
    )
    ano_max = django_filters.NumberFilter(
        field_name="veiculo__ano_modelo", lookup_expr="lte"
    )
    data_entrada_de = django_filters.DateFilter(
        field_name="data_entrada", lookup_expr="gte"
    )
    data_entrada_ate = django_filters.DateFilter(
        field_name="data_entrada", lookup_expr="lte"
    )
    preco_min = django_filters.NumberFilter(
        field_name="preco_anunciado", lookup_expr="gte"
    )
    preco_max = django_filters.NumberFilter(
        field_name="preco_anunciado", lookup_expr="lte"
    )

    situacoes_permitidas = ()
    apenas_abertas = False

    class Meta:
        model = EntradaEstoque
        fields = ()

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        queryset = queryset.filter(situacao__in=self.situacoes_permitidas)
        if self.apenas_abertas:
            queryset = queryset.filter(encerrada=False)
        return queryset

    def filtrar_veiculo(self, queryset, name, value):
        criterio = (
            Q(veiculo__modelo__marca__nome__icontains=value)
            | Q(veiculo__modelo__nome__icontains=value)
            | Q(veiculo__placa__icontains=value)
        )
        try:
            codigo = UUID(value)
        except ValueError:
            pass
        else:
            criterio |= Q(veiculo__codigo_interno=codigo)
        return queryset.filter(criterio)


class EstoqueAtualFilter(EntradaEstoqueRelatorioFilter):
    situacao = django_filters.MultipleChoiceFilter(
        choices=tuple(
            choice
            for choice in EntradaEstoque.Situacao.choices
            if choice[0] in ESTOQUE_ATUAL_SITUACOES
        )
    )
    situacoes_permitidas = ESTOQUE_ATUAL_SITUACOES
    apenas_abertas = True


class EstoqueGeralFilter(EntradaEstoqueRelatorioFilter):
    situacao = django_filters.MultipleChoiceFilter(
        choices=EntradaEstoque.Situacao.choices
    )
    data_saida_de = django_filters.DateFilter(
        field_name="data_saida", lookup_expr="gte"
    )
    data_saida_ate = django_filters.DateFilter(
        field_name="data_saida", lookup_expr="lte"
    )
    situacoes_permitidas = TODAS_SITUACOES
