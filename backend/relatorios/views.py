from django.core.exceptions import ValidationError
from django.http import HttpResponse, HttpResponseBadRequest
from django.template.loader import render_to_string
from django.utils import timezone

from .services.estoque_service import (
    get_current_inventory_report,
    get_general_inventory_report,
)
from .services.pdf_engine import render_pdf


def _render_report(request, *, report_service, template_name, filename):
    try:
        context = report_service(request.GET)
    except ValidationError as error:
        return HttpResponseBadRequest("; ".join(error.messages))

    context["emitted_at"] = timezone.localtime()
    html = render_to_string(template_name, context, request=request)
    pdf = render_pdf(html, base_url=request.build_absolute_uri("/"))
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


def estoque_atual(request):
    return _render_report(
        request,
        report_service=get_current_inventory_report,
        template_name="relatorios/estoque_atual.html",
        filename="estoque-atual.pdf",
    )


def estoque_geral(request):
    return _render_report(
        request,
        report_service=get_general_inventory_report,
        template_name="relatorios/estoque_geral.html",
        filename="estoque-geral.pdf",
    )