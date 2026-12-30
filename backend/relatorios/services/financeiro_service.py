import calendar
from datetime import date

from django import forms
from django.utils import timezone

from financeiro.models import CategoriaFinanceira, MovimentacaoCaixa
from financeiro.selectors import fluxo_caixa


class FiltroFluxoFinanceiroForm(forms.Form):
    mes = forms.IntegerField(min_value=1, max_value=12)
    ano = forms.IntegerField(min_value=2000, max_value=9999)
    categoria = forms.ModelChoiceField(
        queryset=CategoriaFinanceira.objects.all(),
        required=False,
    )
    tipo = forms.ChoiceField(
        choices=(("", "Todas"), *MovimentacaoCaixa.Tipo.choices),
        required=False,
    )

    def __init__(self, *args, **kwargs):
        data = kwargs.get("data")
        if data is None:
            hoje = timezone.localdate()
            kwargs["data"] = {
                "mes": hoje.month,
                "ano": hoje.year,
            }
        super().__init__(*args, **kwargs)


def get_cash_flow_report(params=None):
    filtro = FiltroFluxoFinanceiroForm(data=params)
    if not filtro.is_valid():
        return {"filterset": filtro}
    limpo = filtro.cleaned_data
    ultimo_dia = calendar.monthrange(limpo["ano"], limpo["mes"])[1]
    inicio = date(limpo["ano"], limpo["mes"], 1)
    fim = date(limpo["ano"], limpo["mes"], ultimo_dia)
    dados = fluxo_caixa(
        data_inicio=inicio,
        data_fim=fim,
        categoria_id=limpo["categoria"].pk if limpo["categoria"] else None,
        tipo=limpo["tipo"] or None,
    )
    return {
        "filterset": filtro,
        "report": dados,
        "period": f"{limpo['mes']:02d}/{limpo['ano']}",
    }
