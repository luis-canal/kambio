import django_filters
from django.db.models import Q

from estoque.models import Veiculo


ESTOQUE_ATUAL_SITUACOES = (
	Veiculo.Situacao.EM_PREPARACAO,
	Veiculo.Situacao.DISPONIVEL,
	Veiculo.Situacao.RESERVADO,
)
TODAS_SITUACOES = tuple(choice for choice, _ in Veiculo.Situacao.choices)


class VeiculoRelatorioFilter(django_filters.FilterSet):
	situacao = django_filters.MultipleChoiceFilter(
		choices=Veiculo.Situacao.choices
	)
	busca = django_filters.CharFilter(method="filtrar_marca_modelo")
	ano_min = django_filters.NumberFilter(
		field_name="ano_modelo", lookup_expr="gte"
	)
	ano_max = django_filters.NumberFilter(
		field_name="ano_modelo", lookup_expr="lte"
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

	class Meta:
		model = Veiculo
		fields = ()

	def filter_queryset(self, queryset):
		queryset = super().filter_queryset(queryset)
		return queryset.filter(situacao__in=self.situacoes_permitidas)

	def filtrar_marca_modelo(self, queryset, name, value):
		return queryset.filter(
			Q(modelo__marca__nome__icontains=value)
			| Q(modelo__nome__icontains=value)
		)


class EstoqueAtualFilter(VeiculoRelatorioFilter):
	situacao = django_filters.MultipleChoiceFilter(
		choices=tuple(
			choice
			for choice in Veiculo.Situacao.choices
			if choice[0] in ESTOQUE_ATUAL_SITUACOES
		)
	)
	situacoes_permitidas = ESTOQUE_ATUAL_SITUACOES


class EstoqueGeralFilter(VeiculoRelatorioFilter):
	situacao = django_filters.MultipleChoiceFilter(
		choices=Veiculo.Situacao.choices
	)
	data_saida_de = django_filters.DateFilter(
		field_name="data_venda", lookup_expr="gte"
	)
	data_saida_ate = django_filters.DateFilter(
		field_name="data_venda", lookup_expr="lte"
	)
	situacoes_permitidas = TODAS_SITUACOES