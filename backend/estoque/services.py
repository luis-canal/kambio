from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import EntradaEstoque, MovimentacaoEstoque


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
