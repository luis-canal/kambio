from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.http import HttpResponse, HttpResponseBadRequest
from django.template.loader import render_to_string
from django.utils import timezone

from financeiro.models import MovimentacaoCaixa
from relatorios.services.financeiro_service import get_cash_flow_report

from estoque.models import EntradaEstoque
from .services.estoque_service import (
    get_current_inventory_report,
    get_general_inventory_report,
)
from .services.pdf_engine import render_pdf


def _format_money(value):
    formatted = f"{value:,.2f}"
    return formatted.replace(",", "_").replace(".", ",").replace("_", ".")


def _format_date(value):
    return value.strftime("%d/%m/%Y")


def _format_range(label, start, end, formatter=str):
    if start is not None and end is not None:
        value = f"{formatter(start)} a {formatter(end)}"
    elif start is not None:
        value = f"a partir de {formatter(start)}"
    elif end is not None:
        value = f"até {formatter(end)}"
    else:
        return None
    return f"{label}: {value}"


def _get_filter_summary(filterset):
    cleaned = filterset.form.cleaned_data
    labels = dict(EntradaEstoque.Situacao.choices)
    selected_statuses = cleaned.get("situacao") or filterset.situacoes_permitidas
    summary = [
        "Situação: " + " | ".join(labels[status] for status in selected_statuses)
    ]

    if cleaned.get("busca"):
        summary.append(f"Marca/modelo: {cleaned['busca']}")

    ranges = (
        _format_range(
            "Ano modelo",
            cleaned.get("ano_min"),
            cleaned.get("ano_max"),
        ),
        _format_range(
            "Entrada",
            cleaned.get("data_entrada_de"),
            cleaned.get("data_entrada_ate"),
            _format_date,
        ),
        _format_range(
            "Preço anunciado",
            cleaned.get("preco_min"),
            cleaned.get("preco_max"),
            lambda value: f"R$ {_format_money(value)}",
        ),
        _format_range(
            "Saída",
            cleaned.get("data_saida_de"),
            cleaned.get("data_saida_ate"),
            _format_date,
        ),
    )
    summary.extend(value for value in ranges if value)
    return summary


def _render_report(request, *, report_service, template_name, filename):
    try:
        context = report_service(request.GET)
    except ValidationError as error:
        return HttpResponseBadRequest("; ".join(error.messages))

    context["emitted_at"] = timezone.localtime()
    context["filters_applied"] = _get_filter_summary(context["filterset"])
    html = render_to_string(template_name, context, request=request)
    pdf = render_pdf(html, base_url=request.build_absolute_uri("/"))
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


@login_required
@permission_required("estoque.view_inventory_analytics", raise_exception=True)
def estoque_atual(request):
    return _render_report(
        request,
        report_service=get_current_inventory_report,
        template_name="relatorios/estoque_atual.html",
        filename="estoque-atual.pdf",
    )


@login_required
@permission_required("estoque.view_inventory_analytics", raise_exception=True)
def estoque_geral(request):
    return _render_report(
        request,
        report_service=get_general_inventory_report,
        template_name="relatorios/estoque_geral.html",
        filename="estoque-geral.pdf",
    )


@login_required
@permission_required("financeiro.view_analise_financeira", raise_exception=True)
def fluxo_caixa_financeiro(request):
    context = get_cash_flow_report(request.GET or None)
    if not context["filterset"].is_valid():
        return HttpResponseBadRequest(
            "; ".join(
                f"{campo}: {', '.join(erro)}"
                for campo, erro in context["filterset"].errors.items()
            )
        )
    context["emitted_at"] = timezone.localtime()
    context["filters_applied"] = [
        f"Período: {context['period']}",
        *(
            [f"Categoria: {context['filterset'].cleaned_data['categoria']}"]
            if context["filterset"].cleaned_data["categoria"]
            else []
        ),
        *(
            [
                "Tipo: "
                + dict(MovimentacaoCaixa.Tipo.choices)[
                    context["filterset"].cleaned_data["tipo"]
                ]
            ]
            if context["filterset"].cleaned_data["tipo"]
            else []
        ),
    ]
    html = render_to_string(
        "relatorios/fluxo_caixa_financeiro.html",
        context,
        request=request,
    )
    pdf = render_pdf(html, base_url=request.build_absolute_uri("/"))
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        'inline; filename="fluxo-caixa-financeiro.pdf"'
    )
    return response