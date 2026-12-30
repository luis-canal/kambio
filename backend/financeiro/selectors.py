from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Sum
from django.utils import timezone

from .models import (
    AlocacaoMovimentacao,
    CategoriaFinanceira,
    ContaFinanceira,
    MovimentacaoCaixa,
    ParcelaFinanceira,
    TituloFinanceiro,
)


def _zero(valor):
    return valor or Decimal("0.00")


def saldo_conta(conta):
    entradas = _zero(
        conta.movimentacoes.filter(tipo=MovimentacaoCaixa.Tipo.ENTRADA).aggregate(
            total=Sum("valor")
        )["total"]
    )
    saidas = _zero(
        conta.movimentacoes.filter(tipo=MovimentacaoCaixa.Tipo.SAIDA).aggregate(
            total=Sum("valor")
        )["total"]
    )
    return conta.saldo_inicial + entradas - saidas


def saldos_contas():
    return [
        {
            "conta": conta,
            "saldo": saldo_conta(conta),
        }
        for conta in ContaFinanceira.objects.order_by("nome")
    ]


def fluxo_caixa(
    *,
    data_inicio,
    data_fim,
    categoria_id=None,
    tipo=None,
):
    alocacoes = (
        AlocacaoMovimentacao.objects.select_related(
            "movimentacao__conta",
            "movimentacao__responsavel",
            "parcela__titulo__categoria",
            "parcela__titulo__cliente",
            "parcela__titulo__veiculo",
        )
        .filter(
            movimentacao__data__gte=data_inicio,
            movimentacao__data__lte=data_fim,
            movimentacao__transferencia__isnull=True,
        )
        .order_by("movimentacao__data", "movimentacao_id", "pk")
    )
    if tipo:
        alocacoes = alocacoes.filter(movimentacao__tipo=tipo)
    if categoria_id:
        categoria_ids = [categoria_id]
        categoria_ids.extend(
            CategoriaFinanceira.objects.filter(
                categoria_pai_id=categoria_id
            ).values_list("pk", flat=True)
        )
        alocacoes = alocacoes.filter(
            parcela__titulo__categoria_id__in=categoria_ids
        )

    linhas = []
    total_entradas = Decimal("0.00")
    total_saidas = Decimal("0.00")
    for alocacao in alocacoes:
        movimentacao = alocacao.movimentacao
        titulo = alocacao.parcela.titulo
        valor = alocacao.valor
        if movimentacao.tipo == MovimentacaoCaixa.Tipo.ENTRADA:
            total_entradas += valor
        else:
            total_saidas += valor
        linhas.append(
            {
                "data": movimentacao.data,
                "descricao": titulo.descricao,
                "categoria": str(titulo.categoria),
                "tipo": movimentacao.tipo,
                "valor": valor,
                "conta": movimentacao.conta.nome,
                "forma_pagamento": movimentacao.forma_pagamento,
                "responsavel": (
                    movimentacao.responsavel.full_name
                    or movimentacao.responsavel.get_username()
                    if movimentacao.responsavel
                    else None
                ),
                "veiculo": str(titulo.veiculo) if titulo.veiculo else None,
                "parcela": alocacao.parcela.numero,
            }
        )
    return {
        "linhas": linhas,
        "total_entradas": total_entradas,
        "total_saidas": total_saidas,
        "saldo_liquido": total_entradas - total_saidas,
    }


def fluxo_futuro(*, data_inicio=None, data_fim=None, natureza=None):
    data_inicio = data_inicio or timezone.localdate()
    parcelas = (
        ParcelaFinanceira.objects.select_related(
            "titulo__categoria", "titulo__cliente", "titulo__veiculo"
        )
        .prefetch_related("alocacoes")
        .filter(cancelada_em__isnull=True)
        .order_by("data_vencimento", "titulo_id", "numero")
    )
    if data_inicio:
        parcelas = parcelas.filter(data_vencimento__gte=data_inicio)
    if data_fim:
        parcelas = parcelas.filter(data_vencimento__lte=data_fim)
    if natureza:
        parcelas = parcelas.filter(titulo__natureza=natureza)

    linhas = []
    for parcela in parcelas:
        valor_pago = parcela.valor_pago
        saldo = parcela.valor - valor_pago
        if saldo <= 0:
            continue
        linhas.append(
            {
                "parcela": parcela,
                "titulo": parcela.titulo,
                "vencimento": parcela.data_vencimento,
                "valor_em_aberto": saldo,
                "situacao": parcela.situacao,
            }
        )
    return linhas


def contas_abertas(*, vencidas=None):
    hoje = timezone.localdate()
    parcelas = (
        ParcelaFinanceira.objects.select_related("titulo__categoria", "titulo__cliente")
        .prefetch_related("alocacoes")
        .filter(cancelada_em__isnull=True)
        .order_by("data_vencimento", "titulo_id", "numero")
    )
    if vencidas is True:
        parcelas = parcelas.filter(data_vencimento__lt=hoje)
    elif vencidas is False:
        parcelas = parcelas.filter(data_vencimento__gte=hoje)

    resultado = []
    for parcela in parcelas:
        saldo = parcela.saldo_aberto
        if saldo > 0:
            resultado.append({"parcela": parcela, "saldo_aberto": saldo})
    return resultado


def resultado_veiculo(veiculo):
    parcelas = list(
        ParcelaFinanceira.objects.select_related("titulo").filter(
            titulo__veiculo=veiculo,
            cancelada_em__isnull=True,
        )
    )
    valores_ativos_por_titulo = {}
    titulos_por_id = {}
    for parcela in parcelas:
        titulos_por_id[parcela.titulo_id] = parcela.titulo
        valores_ativos_por_titulo[parcela.titulo_id] = (
            valores_ativos_por_titulo.get(parcela.titulo_id, Decimal("0.00"))
            + parcela.valor
        )

    custos_contratados = Decimal("0.00")
    receitas_contratadas = Decimal("0.00")
    receita_negociada = Decimal("0.00")
    for titulo_id, valor_ativo in valores_ativos_por_titulo.items():
        titulo = titulos_por_id[titulo_id]
        if titulo.natureza == TituloFinanceiro.Natureza.A_PAGAR:
            custos_contratados += valor_ativo
            continue
        receitas_contratadas += valor_ativo
        valor_bruto = titulo.valor_bruto or titulo.valor
        receita_negociada += (
            valor_bruto * valor_ativo / titulo.valor
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    descontos = receita_negociada - receitas_contratadas
    alocacoes = AlocacaoMovimentacao.objects.filter(
        parcela__titulo__veiculo=veiculo,
        movimentacao__transferencia__isnull=True,
    )
    custos_pagos = _zero(
        alocacoes.filter(
            movimentacao__tipo=MovimentacaoCaixa.Tipo.SAIDA
        ).aggregate(total=Sum("valor"))["total"]
    )
    receitas_recebidas = _zero(
        alocacoes.filter(
            movimentacao__tipo=MovimentacaoCaixa.Tipo.ENTRADA
        ).aggregate(total=Sum("valor"))["total"]
    )
    return {
        "receita_contratada": receitas_contratadas,
        "receita_negociada": receita_negociada,
        "descontos": descontos,
        "custos_contratados": custos_contratados,
        "resultado_bruto": receitas_contratadas - custos_contratados,
        "custos_pagos": custos_pagos,
        "custos_pendentes": custos_contratados - custos_pagos,
        "receita_recebida": receitas_recebidas,
        "receita_pendente": receitas_contratadas - receitas_recebidas,
    }
