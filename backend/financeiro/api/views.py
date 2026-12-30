from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import BasePermission, DjangoModelPermissions
from rest_framework.response import Response

from auditoria.models import RegistroAuditoria
from auditoria.services import record_change, snapshot
from estoque.models import Veiculo
from financeiro.models import (
    AnexoFinanceiro,
    CategoriaFinanceira,
    ContaFinanceira,
    FechamentoFinanceiro,
    MovimentacaoCaixa,
    TituloFinanceiro,
    TransferenciaConta,
)
from financeiro.selectors import (
    contas_abertas,
    fluxo_caixa,
    fluxo_futuro,
    resultado_veiculo,
    saldos_contas,
)
from financeiro.services import cancelar_parcela, cancelar_titulo

from .filters import MovimentacaoCaixaFilter, TituloFinanceiroFilter
from .serializers import (
    AnexoFinanceiroSerializer,
    CategoriaFinanceiraSerializer,
    ContaFinanceiraSerializer,
    FechamentoFinanceiroSerializer,
    FiltroFluxoCaixaSerializer,
    FiltroFluxoFuturoSerializer,
    MovimentacaoCaixaSerializer,
    RegistrarMovimentacaoSerializer,
    ReabrirPeriodoSerializer,
    TituloFinanceiroSerializer,
    TransferenciaContaSerializer,
)


class PermissaoAlteracaoFinanceira(BasePermission):
    def has_permission(self, request, view):
        mapa = {
            "cancelar": "financeiro.change_titulofinanceiro",
            "desativar": "financeiro.change_contafinanceira",
            "reabrir": "financeiro.change_fechamentofinanceiro",
        }
        permissao = mapa.get(getattr(view, "action", ""))
        return bool(permissao and request.user.has_perm(permissao))


class PermissaoAnaliseFinanceira(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm(
            "financeiro.view_analise_financeira"
        )


class FinanceiroModelViewSet(viewsets.ModelViewSet):
    permission_classes = (DjangoModelPermissions,)
    ordering_fields = ()
    ordering = ("pk",)

    def perform_create(self, serializer):
        with transaction.atomic():
            instancia = serializer.save()
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.CRIACAO,
            )

    def perform_update(self, serializer):
        antes = snapshot(serializer.instance)
        with transaction.atomic():
            instancia = serializer.save()
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.ALTERACAO,
                before=antes,
            )

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed("DELETE")


class CategoriaFinanceiraViewSet(FinanceiroModelViewSet):
    queryset = CategoriaFinanceira.objects.select_related("categoria_pai")
    serializer_class = CategoriaFinanceiraSerializer
    search_fields = ("nome", "categoria_pai__nome")
    ordering_fields = ("nome", "natureza", "id")
    ordering = ("natureza", "nome")
    filterset_fields = ("natureza", "categoria_pai", "ativa")


class ContaFinanceiraViewSet(FinanceiroModelViewSet):
    queryset = ContaFinanceira.objects.all()
    serializer_class = ContaFinanceiraSerializer
    search_fields = ("nome",)
    ordering_fields = ("nome", "tipo", "id")
    ordering = ("nome",)
    filterset_fields = ("tipo", "ativa")

    def get_permissions(self):
        if getattr(self, "action", None) == "desativar":
            return [PermissaoAlteracaoFinanceira()]
        return super().get_permissions()

    @action(detail=True, methods=("post",))
    def desativar(self, request, pk=None):
        conta = self.get_object()
        if conta.ativa:
            antes = snapshot(conta)
            with transaction.atomic():
                conta.ativa = False
                conta.save(update_fields=("ativa",))
                record_change(
                    request.user,
                    conta,
                    RegistroAuditoria.Acao.ALTERACAO,
                    before=antes,
                )
        return Response(self.get_serializer(conta).data)


class TituloFinanceiroViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    queryset = (
        TituloFinanceiro.objects.select_related(
            "categoria", "cliente", "veiculo", "criado_por"
        )
        .prefetch_related("parcelas__alocacoes")
        .all()
    )
    serializer_class = TituloFinanceiroSerializer
    permission_classes = (DjangoModelPermissions,)
    filterset_class = TituloFinanceiroFilter
    search_fields = (
        "descricao",
        "cliente__nome",
        "veiculo__placa",
        "veiculo__modelo__nome",
    )
    ordering_fields = ("data_competencia", "data_emissao", "valor", "id")
    ordering = ("-data_competencia", "-id")

    def get_permissions(self):
        if getattr(self, "action", None) == "cancelar":
            return [PermissaoAlteracaoFinanceira()]
        return super().get_permissions()

    @action(detail=True, methods=("post",))
    def cancelar(self, request, pk=None):
        titulo = self.get_object()
        parcela_id = request.data.get("parcela_id")
        try:
            if parcela_id:
                from financeiro.models import ParcelaFinanceira

                parcela_obj = get_object_or_404(
                    ParcelaFinanceira,
                    pk=parcela_id,
                    titulo=titulo,
                )
                parcela = cancelar_parcela(
                    parcela_obj.pk,
                    responsavel=request.user,
                )
            else:
                cancelar_titulo(titulo.pk, responsavel=request.user)
        except DjangoValidationError as erro:
            raise ValidationError(
                getattr(erro, "message_dict", erro.messages)
            ) from erro
        titulo.refresh_from_db()
        return Response(self.get_serializer(titulo).data)


class RegistrarMovimentacaoViewSet(mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = RegistrarMovimentacaoSerializer
    permission_classes = (DjangoModelPermissions,)
    queryset = MovimentacaoCaixa.objects.all()


class MovimentacaoCaixaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = (
        MovimentacaoCaixa.objects.select_related(
            "conta", "responsavel", "transferencia"
        )
        .prefetch_related("alocacoes")
        .all()
    )
    serializer_class = MovimentacaoCaixaSerializer
    permission_classes = (DjangoModelPermissions,)
    filterset_class = MovimentacaoCaixaFilter
    search_fields = ("observacoes", "alocacoes__parcela__titulo__descricao")
    ordering_fields = ("data", "valor", "id")
    ordering = ("-data", "-id")


class TransferenciaContaViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    queryset = TransferenciaConta.objects.select_related(
        "conta_origem", "conta_destino", "responsavel"
    )
    serializer_class = TransferenciaContaSerializer
    permission_classes = (DjangoModelPermissions,)
    filterset_fields = ("conta_origem", "conta_destino", "data")
    ordering_fields = ("data", "valor", "id")
    ordering = ("-data", "-id")


class FechamentoFinanceiroViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    queryset = FechamentoFinanceiro.objects.select_related(
        "fechado_por", "reaberto_por"
    )
    serializer_class = FechamentoFinanceiroSerializer
    permission_classes = (DjangoModelPermissions,)

    def get_permissions(self):
        if getattr(self, "action", None) == "reabrir":
            return [PermissaoAlteracaoFinanceira()]
        return super().get_permissions()

    @action(detail=True, methods=("post",))
    def reabrir(self, request, pk=None):
        fechamento = self.get_object()
        serializer = ReabrirPeriodoSerializer(
            data=request.data,
            context={
                "request": request,
                "fechamento_id": fechamento.pk,
            },
        )
        serializer.is_valid(raise_exception=True)
        try:
            fechamento = serializer.save()
        except DjangoValidationError as erro:
            raise ValidationError(
                getattr(erro, "message_dict", erro.messages)
            ) from erro
        return Response(self.get_serializer(fechamento).data)


class AnexoFinanceiroViewSet(FinanceiroModelViewSet):
    queryset = AnexoFinanceiro.objects.select_related(
        "titulo", "movimentacao", "enviado_por"
    )
    serializer_class = AnexoFinanceiroSerializer
    parser_classes = (MultiPartParser, FormParser, JSONParser)
    filterset_fields = ("titulo", "movimentacao")


class SaldosContasViewSet(viewsets.ViewSet):
    permission_classes = (PermissaoAnaliseFinanceira,)

    def list(self, request):
        dados = [
            {
                "conta_id": item["conta"].pk,
                "conta": item["conta"].nome,
                "tipo": item["conta"].tipo,
                "saldo": item["saldo"],
            }
            for item in saldos_contas()
        ]
        return Response(
            {
                "contas": dados,
                "saldo_consolidado": sum(
                    (item["saldo"] for item in dados),
                    start=0,
                ),
            }
        )


class FluxoCaixaViewSet(viewsets.ViewSet):
    permission_classes = (PermissaoAnaliseFinanceira,)

    def list(self, request):
        serializer = FiltroFluxoCaixaSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        filtros = serializer.validated_data
        dados = fluxo_caixa(
            data_inicio=filtros["data_inicio"],
            data_fim=filtros["data_fim"],
            categoria_id=filtros.get("categoria"),
            tipo=filtros.get("tipo"),
        )
        return Response(dados)


class FluxoFuturoViewSet(viewsets.ViewSet):
    permission_classes = (PermissaoAnaliseFinanceira,)

    def list(self, request):
        serializer = FiltroFluxoFuturoSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        dados = fluxo_futuro(
            **serializer.validated_data,
        )
        return Response(
            [
                {
                    "titulo_id": item["titulo"].pk,
                    "descricao": item["titulo"].descricao,
                    "natureza": item["titulo"].natureza,
                    "categoria": str(item["titulo"].categoria),
                    "parcela": item["parcela"].numero,
                    "vencimento": item["vencimento"],
                    "valor_em_aberto": item["valor_em_aberto"],
                    "situacao": item["situacao"],
                }
                for item in dados
            ]
        )


class ContasAbertasViewSet(viewsets.ViewSet):
    permission_classes = (PermissaoAnaliseFinanceira,)

    def list(self, request):
        vencidas_param = request.query_params.get("vencidas")
        vencidas = (
            None
            if vencidas_param is None
            else vencidas_param.lower() in ("true", "1", "sim")
        )
        dados = contas_abertas(vencidas=vencidas)
        return Response(
            [
                {
                    "titulo_id": item["parcela"].titulo_id,
                    "descricao": item["parcela"].titulo.descricao,
                    "natureza": item["parcela"].titulo.natureza,
                    "categoria": str(item["parcela"].titulo.categoria),
                    "parcela": item["parcela"].numero,
                    "vencimento": item["parcela"].data_vencimento,
                    "saldo_aberto": item["saldo_aberto"],
                }
                for item in dados
            ]
        )


class ResultadoVeiculoViewSet(viewsets.ViewSet):
    permission_classes = (PermissaoAnaliseFinanceira,)

    def retrieve(self, request, pk=None):
        veiculo = get_object_or_404(Veiculo, pk=pk)
        dados = resultado_veiculo(veiculo)
        dados["veiculo_id"] = veiculo.pk
        dados["veiculo"] = str(veiculo)
        return Response(dados)
