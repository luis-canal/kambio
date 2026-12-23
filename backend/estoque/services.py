from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (
    EntradaEstoque,
    HistoricoQuilometragem,
    MovimentacaoEstoque,
    Veiculo,
)


TRANSICOES_PERMITIDAS = {
    EntradaEstoque.Situacao.EM_PREPARACAO: {
        EntradaEstoque.Situacao.DISPONIVEL,
        EntradaEstoque.Situacao.RETIRADO,
    },
    EntradaEstoque.Situacao.DISPONIVEL: {
        EntradaEstoque.Situacao.EM_PREPARACAO,
        EntradaEstoque.Situacao.RESERVADO,
        EntradaEstoque.Situacao.VENDIDO,
        EntradaEstoque.Situacao.RETIRADO,
    },
    EntradaEstoque.Situacao.RESERVADO: {
        EntradaEstoque.Situacao.DISPONIVEL,
        EntradaEstoque.Situacao.VENDIDO,
        EntradaEstoque.Situacao.RETIRADO,
    },
}


@transaction.atomic
def criar_entrada(*, responsavel=None, **dados):
    entrada = EntradaEstoque(**dados)
    entrada.full_clean()
    entrada.save()
    MovimentacaoEstoque.objects.create(
        entrada=entrada,
        situacao_nova=entrada.situacao,
        responsavel=responsavel,
        motivo="Entrada criada.",
    )
    return entrada


@transaction.atomic
def alterar_situacao_entrada(
    entrada_id,
    nova_situacao,
    *,
    responsavel=None,
    motivo="",
):
    entrada = EntradaEstoque.objects.select_for_update().get(pk=entrada_id)
    permitidas = TRANSICOES_PERMITIDAS.get(entrada.situacao, set())
    if nova_situacao not in permitidas:
        raise ValidationError(
            f"Não é permitido alterar a situação de "
            f"{entrada.get_situacao_display()} para "
            f"{dict(EntradaEstoque.Situacao.choices).get(nova_situacao, nova_situacao)}."
        )

    anterior = entrada.situacao
    entrada.situacao = nova_situacao
    if nova_situacao in (
        EntradaEstoque.Situacao.VENDIDO,
        EntradaEstoque.Situacao.RETIRADO,
    ):
        entrada.encerrada = True
        entrada.data_saida = timezone.localdate()
    entrada.full_clean()
    entrada.save(
        update_fields=(
            "situacao",
            "encerrada",
            "data_saida",
            "atualizada_em",
        )
    )
    MovimentacaoEstoque.objects.create(
        entrada=entrada,
        situacao_anterior=anterior,
        situacao_nova=nova_situacao,
        responsavel=responsavel,
        motivo=motivo,
    )
    return entrada


def confirmar_saida_vendida(entrada_id, *, responsavel=None, motivo=""):
    return alterar_situacao_entrada(
        entrada_id,
        EntradaEstoque.Situacao.VENDIDO,
        responsavel=responsavel,
        motivo=motivo,
    )


def reservar_entrada(entrada_id, *, responsavel=None, motivo=""):
    return alterar_situacao_entrada(
        entrada_id,
        EntradaEstoque.Situacao.RESERVADO,
        responsavel=responsavel,
        motivo=motivo,
    )


def cancelar_reserva(entrada_id, *, responsavel=None, motivo=""):
    return alterar_situacao_entrada(
        entrada_id,
        EntradaEstoque.Situacao.DISPONIVEL,
        responsavel=responsavel,
        motivo=motivo,
    )


def registrar_medicao_inicial(veiculo, *, responsavel=None):
    if veiculo.quilometragem is None:
        return None
    medicao = veiculo.historico_quilometragem.order_by("-pk").first()
    if medicao is None:
        return None
    medicao.responsavel = responsavel
    medicao.save(update_fields=("responsavel",))
    return medicao


@transaction.atomic
def registrar_quilometragem(
    veiculo_id,
    quilometragem,
    *,
    responsavel=None,
    motivo="",
):
    veiculo = Veiculo.objects.select_for_update().get(pk=veiculo_id)
    if (
        veiculo.quilometragem is not None
        and quilometragem < veiculo.quilometragem
    ):
        raise ValidationError(
            "A quilometragem não pode ser menor que a medição anterior."
        )

    historico = HistoricoQuilometragem.objects.filter(veiculo=veiculo)
    if not historico.exists() and veiculo.quilometragem is not None:
        HistoricoQuilometragem.objects.create(
            veiculo=veiculo,
            quilometragem=veiculo.quilometragem,
            registrado_em=veiculo.criado_em,
            motivo="Valor inicial registrado; histórico anterior indisponível.",
        )
    ultima_medicao_id = (
        historico
        .order_by("-pk")
        .values_list("pk", flat=True)
        .first()
        or 0
    )
    veiculo.quilometragem = quilometragem
    veiculo.save(update_fields=("quilometragem", "atualizado_em"))
    medicao = (
        HistoricoQuilometragem.objects.filter(
            veiculo=veiculo, pk__gt=ultima_medicao_id
        )
        .order_by("-pk")
        .first()
    )
    if medicao is None:
        medicao = HistoricoQuilometragem.objects.create(
            veiculo=veiculo,
            quilometragem=quilometragem,
        )
    medicao.responsavel = responsavel
    medicao.motivo = motivo
    medicao.save(update_fields=("responsavel", "motivo"))
    return medicao


def validar_exclusao_veiculo_sem_operacoes(veiculo):
    if veiculo.entradas_estoque.exists():
        raise ValidationError(
            "Veículos com operações de estoque não podem ser excluídos."
        )
