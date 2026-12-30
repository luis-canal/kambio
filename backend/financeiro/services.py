from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from auditoria.services import record_change

from .models import (
    AlocacaoMovimentacao,
    CategoriaFinanceira,
    ContaFinanceira,
    FechamentoFinanceiro,
    MovimentacaoCaixa,
    ParcelaFinanceira,
    TituloFinanceiro,
    TransferenciaConta,
)


def _registrar_auditoria(responsavel, instancia, acao):
    return record_change(responsavel, instancia, acao)


def _validar_periodo_aberto(data):
    fechado = FechamentoFinanceiro.objects.filter(
        ano=data.year,
        mes=data.month,
        fechado_em__isnull=False,
        reaberto_em__isnull=True,
    ).exists()
    if fechado:
        raise ValidationError(
            f"O período {data.month:02d}/{data.year} está fechado."
        )


def _idempotencia_corresponde(titulo, dados, parcelas):
    campos = {
        "descricao": "descricao",
        "natureza": "natureza",
        "categoria_id": "categoria_id",
        "valor": "valor",
        "valor_bruto": "valor_bruto",
        "data_competencia": "data_competencia",
        "data_emissao": "data_emissao",
        "cliente_id": "cliente_id",
        "veiculo_id": "veiculo_id",
        "observacoes": "observacoes",
        "origem_tipo": "origem_tipo",
        "origem_id": "origem_id",
    }
    for entrada, atributo in campos.items():
        recebido = dados.get(entrada)
        atual = getattr(titulo, atributo)
        if recebido is None and isinstance(atual, str):
            recebido = ""
        if recebido != atual:
            return False
    atuais = list(
        titulo.parcelas.order_by("numero").values(
            "numero", "valor", "data_vencimento", "observacoes"
        )
    )
    esperadas = [
        {
            "numero": parcela.get("numero", indice),
            "valor": parcela["valor"],
            "data_vencimento": parcela["data_vencimento"],
            "observacoes": parcela.get("observacoes", ""),
        }
        for indice, parcela in enumerate(parcelas, start=1)
    ]
    return atuais == esperadas


@transaction.atomic
def criar_titulo(*, dados, parcelas, responsavel=None):
    dados = dict(dados)
    dados.setdefault("data_emissao", timezone.localdate())
    dados.setdefault("valor_bruto", dados["valor"])
    chave = dados.get("chave_idempotencia")
    if chave:
        existente = TituloFinanceiro.objects.filter(
            chave_idempotencia=chave
        ).first()
        if existente:
            if _idempotencia_corresponde(existente, dados, parcelas):
                return existente
            raise ValidationError(
                {"chave_idempotencia": "A chave já foi utilizada com dados diferentes."}
            )

    if not parcelas:
        raise ValidationError({"parcelas": "Informe ao menos uma parcela."})

    valor_total = sum(
        (parcela["valor"] for parcela in parcelas), Decimal("0.00")
    )
    if valor_total != dados["valor"]:
        raise ValidationError(
            {"parcelas": "A soma das parcelas deve ser igual ao valor do título."}
        )
    _validar_periodo_aberto(dados["data_competencia"])
    for parcela in parcelas:
        _validar_periodo_aberto(parcela["data_vencimento"])

    categoria_id = dados.get("categoria_id")
    if categoria_id is None and dados.get("categoria") is not None:
        categoria_id = dados["categoria"].pk
    categoria = CategoriaFinanceira.objects.get(pk=categoria_id)
    natureza_esperada = (
        CategoriaFinanceira.Natureza.DESPESA
        if dados["natureza"] == TituloFinanceiro.Natureza.A_PAGAR
        else CategoriaFinanceira.Natureza.RECEITA
    )
    if not categoria.ativa or categoria.natureza != natureza_esperada:
        raise ValidationError(
            {"categoria": "Selecione uma categoria ativa da natureza correspondente."}
        )

    titulo = TituloFinanceiro(**dados, criado_por=responsavel)
    titulo.full_clean()
    try:
        with transaction.atomic():
            titulo.save()
    except IntegrityError:
        if not chave:
            raise
        existente = TituloFinanceiro.objects.filter(
            chave_idempotencia=chave
        ).first()
        if existente and _idempotencia_corresponde(
            existente, dados, parcelas
        ):
            return existente
        if existente:
            raise ValidationError(
                {"chave_idempotencia": "A chave já foi utilizada com dados diferentes."}
            )
        raise
    _registrar_auditoria(responsavel, titulo, "create")

    for indice, dados_parcela in enumerate(parcelas, start=1):
        parcela = ParcelaFinanceira(
            titulo=titulo,
            numero=dados_parcela.get("numero", indice),
            valor=dados_parcela["valor"],
            data_vencimento=dados_parcela["data_vencimento"],
            observacoes=dados_parcela.get("observacoes", ""),
        )
        parcela.full_clean()
        parcela.save()
        _registrar_auditoria(responsavel, parcela, "create")
    return titulo


@transaction.atomic
def registrar_movimentacao(
    *,
    tipo,
    valor,
    data,
    conta_id,
    forma_pagamento,
    alocacoes,
    responsavel=None,
    observacoes="",
    chave_idempotencia=None,
):
    if alocacoes:
        ids_informados = [item["parcela_id"] for item in alocacoes]
        if len(ids_informados) != len(set(ids_informados)):
            raise ValidationError(
                {"alocacoes": "Cada parcela deve aparecer uma única vez na movimentação."}
            )
    if chave_idempotencia:
        existente = MovimentacaoCaixa.objects.filter(
            chave_idempotencia=chave_idempotencia
        ).first()
        if existente:
            esperado = (
                existente.tipo == tipo
                and existente.valor == valor
                and existente.data == data
                and existente.conta_id == conta_id
                and existente.forma_pagamento == forma_pagamento
                and existente.observacoes == observacoes
            )
            alocacoes_existentes = {
                item.parcela_id: item.valor
                for item in existente.alocacoes.all()
            }
            alocacoes_recebidas = {
                item["parcela_id"]: item["valor"] for item in alocacoes
            }
            esperado = esperado and alocacoes_existentes == alocacoes_recebidas
            if esperado:
                return existente
            raise ValidationError(
                {"chave_idempotencia": "A chave já foi utilizada com dados diferentes."}
            )
    if not alocacoes:
        raise ValidationError({"alocacoes": "Associe a movimentação a ao menos uma parcela."})
    if sum((item["valor"] for item in alocacoes), Decimal("0.00")) != valor:
        raise ValidationError(
            {"alocacoes": "A soma das alocações deve ser igual ao valor da movimentação."}
        )
    _validar_periodo_aberto(data)

    conta = ContaFinanceira.objects.select_for_update().get(pk=conta_id)
    if not conta.ativa:
        raise ValidationError({"conta": "A conta financeira está inativa."})
    if data < conta.data_saldo_inicial:
        raise ValidationError(
            {"data": "A movimentação não pode anteceder o saldo inicial da conta."}
        )

    ids_parcelas = [item["parcela_id"] for item in alocacoes]
    parcelas = {
        parcela.pk: parcela
        for parcela in ParcelaFinanceira.objects.select_for_update()
        .select_related("titulo")
        .filter(pk__in=ids_parcelas)
    }
    if len(parcelas) != len(set(ids_parcelas)):
        raise ValidationError({"alocacoes": "Uma parcela informada não existe."})

    for item in alocacoes:
        parcela = parcelas[item["parcela_id"]]
        tipo_esperado = (
            MovimentacaoCaixa.Tipo.SAIDA
            if parcela.titulo.natureza == TituloFinanceiro.Natureza.A_PAGAR
            else MovimentacaoCaixa.Tipo.ENTRADA
        )
        if tipo != tipo_esperado:
            raise ValidationError(
                {"tipo": "O tipo da movimentação não corresponde à natureza da parcela."}
            )
        if parcela.cancelada:
            raise ValidationError(
                {"alocacoes": f"A parcela {parcela.numero} está cancelada."}
            )
        ja_alocado = parcela.alocacoes.aggregate(total=Sum("valor"))["total"] or Decimal("0.00")
        if ja_alocado + item["valor"] > parcela.valor:
            raise ValidationError(
                {"alocacoes": f"A alocação excede o saldo da parcela {parcela.numero}."}
            )
        _validar_periodo_aberto(parcela.data_vencimento)

    movimentacao = MovimentacaoCaixa(
        tipo=tipo,
        valor=valor,
        data=data,
        conta=conta,
        forma_pagamento=forma_pagamento,
        responsavel=responsavel,
        observacoes=observacoes,
        chave_idempotencia=chave_idempotencia,
    )
    movimentacao.full_clean()
    try:
        with transaction.atomic():
            movimentacao.save()
    except IntegrityError:
        if not chave_idempotencia:
            raise
        existente = MovimentacaoCaixa.objects.filter(
            chave_idempotencia=chave_idempotencia
        ).first()
        if existente:
            alocacoes_existentes = {
                item.parcela_id: item.valor
                for item in existente.alocacoes.all()
            }
            alocacoes_recebidas = {
                item["parcela_id"]: item["valor"] for item in alocacoes
            }
            if (
                existente.tipo == tipo
                and existente.valor == valor
                and existente.data == data
                and existente.conta_id == conta_id
                and existente.forma_pagamento == forma_pagamento
                and existente.observacoes == observacoes
                and alocacoes_existentes == alocacoes_recebidas
            ):
                return existente
            raise ValidationError(
                {"chave_idempotencia": "A chave já foi utilizada com dados diferentes."}
            )
        raise
    _registrar_auditoria(responsavel, movimentacao, "create")

    for item in alocacoes:
        alocacao = AlocacaoMovimentacao(
            movimentacao=movimentacao,
            parcela=parcelas[item["parcela_id"]],
            valor=item["valor"],
        )
        alocacao.full_clean()
        alocacao.save()
        _registrar_auditoria(responsavel, alocacao, "create")
    return movimentacao


@transaction.atomic
def cancelar_parcela(parcela_id, *, responsavel=None):
    parcela = ParcelaFinanceira.objects.select_for_update().get(pk=parcela_id)
    if parcela.cancelada:
        return parcela
    if parcela.valor_pago:
        raise ValidationError(
            "Não é possível cancelar uma parcela que já recebeu baixas; registre um estorno."
        )
    _validar_periodo_aberto(parcela.data_vencimento)
    _validar_periodo_aberto(parcela.titulo.data_competencia)
    parcela.cancelada_em = timezone.now()
    parcela.cancelada_por = responsavel
    parcela.full_clean()
    parcela.save(update_fields=("cancelada_em", "cancelada_por"))
    _registrar_auditoria(responsavel, parcela, "update")
    return parcela


@transaction.atomic
def cancelar_titulo(titulo_id, *, responsavel=None):
    titulo = TituloFinanceiro.objects.select_for_update().get(pk=titulo_id)
    parcelas = list(titulo.parcelas.select_for_update().order_by("numero"))
    if not parcelas:
        raise ValidationError("O título não possui parcelas para cancelar.")
    for parcela in parcelas:
        if parcela.cancelada:
            continue
        if parcela.valor_pago:
            raise ValidationError(
                "Não é possível cancelar um título com parcelas parcialmente ou totalmente baixadas."
            )
        _validar_periodo_aberto(parcela.data_vencimento)
    _validar_periodo_aberto(titulo.data_competencia)
    for parcela in parcelas:
        if parcela.cancelada:
            continue
        parcela.cancelada_em = timezone.now()
        parcela.cancelada_por = responsavel
        parcela.save(update_fields=("cancelada_em", "cancelada_por"))
        _registrar_auditoria(responsavel, parcela, "update")
    return titulo


@transaction.atomic
def transferir_contas(
    *,
    conta_origem_id,
    conta_destino_id,
    valor,
    data,
    forma_pagamento,
    responsavel=None,
    observacoes="",
):
    _validar_periodo_aberto(data)
    contas = {
        conta.pk: conta
        for conta in ContaFinanceira.objects.select_for_update().filter(
            pk__in=(conta_origem_id, conta_destino_id)
        )
    }
    if len(contas) != len(set((conta_origem_id, conta_destino_id))):
        raise ValidationError("Uma das contas financeiras não existe.")
    origem = contas[conta_origem_id]
    destino = contas[conta_destino_id]
    if origem.pk == destino.pk:
        raise ValidationError("As contas de origem e destino devem ser diferentes.")
    if not origem.ativa or not destino.ativa:
        raise ValidationError("As contas de origem e destino devem estar ativas.")
    if data < origem.data_saldo_inicial or data < destino.data_saldo_inicial:
        raise ValidationError("A data da transferência antecede o saldo inicial de uma conta.")

    transferencia = TransferenciaConta(
        conta_origem=origem,
        conta_destino=destino,
        valor=valor,
        data=data,
        forma_pagamento=forma_pagamento,
        observacoes=observacoes,
        responsavel=responsavel,
    )
    transferencia.full_clean()
    transferencia.save()
    _registrar_auditoria(responsavel, transferencia, "create")
    for conta, tipo in (
        (origem, MovimentacaoCaixa.Tipo.SAIDA),
        (destino, MovimentacaoCaixa.Tipo.ENTRADA),
    ):
        movimentacao = MovimentacaoCaixa(
            tipo=tipo,
            valor=valor,
            data=data,
            conta=conta,
            forma_pagamento=forma_pagamento,
            responsavel=responsavel,
            observacoes=observacoes,
            transferencia=transferencia,
        )
        movimentacao.full_clean()
        movimentacao.save()
        _registrar_auditoria(responsavel, movimentacao, "create")
    return transferencia


@transaction.atomic
def fechar_periodo(*, ano, mes, responsavel=None, observacoes=""):
    fechamento, criado = FechamentoFinanceiro.objects.select_for_update().get_or_create(
        ano=ano,
        mes=mes,
        defaults={"observacoes": observacoes},
    )
    if fechamento.fechado:
        return fechamento
    fechamento.fechado_em = timezone.now()
    fechamento.fechado_por = responsavel
    fechamento.reaberto_em = None
    fechamento.reaberto_por = None
    if observacoes:
        fechamento.observacoes = observacoes
    fechamento.full_clean()
    fechamento.save()
    _registrar_auditoria(
        responsavel,
        fechamento,
        "create" if criado else "update",
    )
    return fechamento


@transaction.atomic
def reabrir_periodo(fechamento_id, *, responsavel=None, observacoes=""):
    fechamento = FechamentoFinanceiro.objects.select_for_update().get(
        pk=fechamento_id
    )
    if not fechamento.fechado:
        raise ValidationError("O período já está aberto.")
    fechamento.reaberto_em = timezone.now()
    fechamento.reaberto_por = responsavel
    if observacoes:
        fechamento.observacoes = observacoes
    fechamento.full_clean()
    fechamento.save()
    _registrar_auditoria(responsavel, fechamento, "update")
    return fechamento
