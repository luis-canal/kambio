from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Count, DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce

from estoque.models import EntradaEstoque
from estoque.queries import entradas_estoque
from relatorios.filters import EstoqueAtualFilter, EstoqueGeralFilter


MONEY_OUTPUT = DecimalField(max_digits=14, decimal_places=2)


def _sum_or_zero(field_name, *, condition=None):
	total = (
		Sum(field_name, filter=condition)
		if condition is not None
		else Sum(field_name)
	)
	return Coalesce(
		total,
		Value(Decimal("0.00"), output_field=MONEY_OUTPUT),
		output_field=MONEY_OUTPUT,
	)


def _build_report_data(filter_class, params, *, include_sales):
	filters = filter_class(
		data=params if params is not None else {},
		queryset=entradas_estoque(),
	)
	if not filters.is_valid():
		raise ValidationError(filters.errors)

	filtered_entries = filters.qs
	vehicles = filtered_entries.order_by(
		"veiculo__modelo__marca__nome",
		"veiculo__modelo__nome",
		"veiculo__ano_modelo",
		"veiculo__placa",
	)
	aggregate_expressions = {
		"quantidade": Count("pk"),
		"total_entrada": _sum_or_zero("valor_aquisicao"),
		"total_anunciado": _sum_or_zero("preco_anunciado"),
	}
	if include_sales:
		aggregate_expressions["total_venda"] = _sum_or_zero(
			"veiculo__valor_venda",
			condition=Q(
				situacao=EntradaEstoque.Situacao.VENDIDO,
				veiculo__data_venda=F("data_saida"),
			),
		)
	totals = filtered_entries.aggregate(**aggregate_expressions)

	return {
		"filterset": filters,
		"vehicles": vehicles,
		"summary": totals,
	}


def get_current_inventory_report(params=None):
	return _build_report_data(
		EstoqueAtualFilter,
		params,
		include_sales=False,
	)


def get_general_inventory_report(params=None):
	return _build_report_data(
		EstoqueGeralFilter,
		params,
		include_sales=True,
	)