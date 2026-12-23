from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, DjangoModelPermissions
from rest_framework.response import Response

from auditoria.models import RegistroAuditoria
from auditoria.services import record_change, snapshot
from estoque.models import (
    EntradaEstoque,
    HistoricoQuilometragem,
    Marca,
    Modelo,
    MovimentacaoEstoque,
    Veiculo,
)
from estoque.services import (
    alterar_situacao_entrada,
    registrar_medicao_inicial,
    registrar_quilometragem,
    validar_exclusao_veiculo_sem_operacoes,
)

from .filters import EntradaEstoqueFilter, ModeloFilter, VeiculoFilter
from .serializers import (
    AlterarSituacaoEntradaSerializer,
    EntradaEstoqueSerializer,
    HistoricoQuilometragemSerializer,
    MarcaSerializer,
    ModeloSerializer,
    MovimentacaoEstoqueSerializer,
    RegistrarQuilometragemSerializer,
    VeiculoSerializer,
)


class CanChangeStockEntryStatus(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm("estoque.change_stock_entry_status")


class CanChangeVehicleMileage(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm("estoque.change_veiculo")


class CanDeleteVehicleWithoutOperations(BasePermission):
    def has_permission(self, request, view):
        return request.user.has_perm(
            "estoque.delete_vehicle_without_operations"
        )

    def has_object_permission(self, request, view, obj):
        return not obj.entradas_estoque.exists()


class CannotPhysicallyDelete(BasePermission):
    def has_permission(self, request, view):
        return False


class StockModelViewSet(viewsets.ModelViewSet):
    permission_classes = (DjangoModelPermissions,)
    ordering_fields = ()
    ordering = ("pk",)

    def _check_field_permissions(self, model, permissions):
        if self.get_queryset().model is not model:
            return
        if self.request.method not in ("POST", "PUT", "PATCH"):
            return
        for field, permission in permissions.items():
            if field in self.request.data and not self.request.user.has_perm(
                permission
            ):
                raise PermissionDenied(
                    f"Você não tem permissão para alterar {field}."
                )

    def check_permissions(self, request):
        super().check_permissions(request)
        self._check_field_permissions(
            EntradaEstoque,
            {
                "situacao": "estoque.change_stock_entry_status",
                "preco_anunciado": "estoque.change_stock_entry_price",
            },
        )

    def perform_create(self, serializer):
        with transaction.atomic():
            instance = serializer.save()
            record_change(
                self.request.user,
                instance,
                RegistroAuditoria.Acao.CRIACAO,
            )

    def perform_update(self, serializer):
        before = snapshot(serializer.instance)
        with transaction.atomic():
            instance = serializer.save()
            record_change(
                self.request.user,
                instance,
                RegistroAuditoria.Acao.ALTERACAO,
                before=before,
            )

    def perform_destroy(self, instance):
        before = snapshot(instance)
        with transaction.atomic():
            try:
                if isinstance(instance, Veiculo):
                    locked_vehicle = Veiculo.objects.select_for_update().get(
                        pk=instance.pk
                    )
                    validar_exclusao_veiculo_sem_operacoes(locked_vehicle)
                instance.delete()
            except DjangoValidationError as exc:
                raise ValidationError(
                    getattr(exc, "message_dict", exc.messages)
                ) from exc
            except ProtectedError as exc:
                raise ValidationError(
                    "O registro está associado a outros dados e não pode ser excluído."
                ) from exc
            record_change(
                self.request.user,
                instance,
                RegistroAuditoria.Acao.EXCLUSAO,
                before=before,
            )


class MarcaViewSet(StockModelViewSet):
    queryset = Marca.objects.all()
    serializer_class = MarcaSerializer
    search_fields = ("nome",)
    ordering_fields = ("nome", "id")
    ordering = ("nome",)

    def get_permissions(self):
        if getattr(self, "action", None) == "destroy":
            return super().get_permissions() + [CannotPhysicallyDelete()]
        return super().get_permissions()


class ModeloViewSet(StockModelViewSet):
    queryset = Modelo.objects.select_related("marca")
    serializer_class = ModeloSerializer
    filterset_class = ModeloFilter
    search_fields = ("nome", "marca__nome")
    ordering_fields = ("nome", "marca__nome", "id")
    ordering = ("marca__nome", "nome")

    def get_permissions(self):
        if getattr(self, "action", None) == "destroy":
            return super().get_permissions() + [CannotPhysicallyDelete()]
        return super().get_permissions()


class VeiculoViewSet(StockModelViewSet):
    queryset = Veiculo.objects.select_related("modelo__marca")
    serializer_class = VeiculoSerializer
    filterset_class = VeiculoFilter
    search_fields = ("placa", "versao", "modelo__nome", "modelo__marca__nome")
    ordering_fields = (
        "criado_em",
        "ano_fabricacao",
        "ano_modelo",
        "quilometragem",
    )
    ordering = ("-criado_em",)

    def get_permissions(self):
        if getattr(self, "action", None) == "destroy":
            return super().get_permissions() + [
                CanDeleteVehicleWithoutOperations()
            ]
        if getattr(self, "action", None) == "quilometragem":
            if self.request.method == "POST":
                return [CanChangeVehicleMileage()]
            return super().get_permissions()
        return super().get_permissions()

    def perform_create(self, serializer):
        with transaction.atomic():
            instance = serializer.save()
            registrar_medicao_inicial(
                instance, responsavel=self.request.user
            )
            record_change(
                self.request.user,
                instance,
                RegistroAuditoria.Acao.CRIACAO,
            )

    @action(detail=True, methods=("get", "post"), url_path="quilometragem")
    def quilometragem(self, request, pk=None):
        veiculo = self.get_object()
        if request.method == "GET":
            historico = HistoricoQuilometragem.objects.filter(
                veiculo=veiculo
            ).select_related("responsavel")
            return Response(
                HistoricoQuilometragemSerializer(historico, many=True).data
            )

        payload = RegistrarQuilometragemSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        antes = snapshot(veiculo)
        with transaction.atomic():
            try:
                medicao = registrar_quilometragem(
                    veiculo.pk,
                    payload.validated_data["quilometragem"],
                    responsavel=request.user,
                    motivo=payload.validated_data.get("motivo", ""),
                )
            except DjangoValidationError as exc:
                raise ValidationError(
                    getattr(exc, "message_dict", exc.messages)
                ) from exc
            veiculo.refresh_from_db(
                fields=("quilometragem", "atualizado_em")
            )
            record_change(
                request.user,
                veiculo,
                RegistroAuditoria.Acao.ALTERACAO,
                before=antes,
            )
        return Response(
            HistoricoQuilometragemSerializer(medicao).data,
            status=status.HTTP_201_CREATED,
        )


class EntradaEstoqueViewSet(StockModelViewSet):
    queryset = EntradaEstoque.objects.select_related(
        "veiculo__modelo__marca"
    )
    serializer_class = EntradaEstoqueSerializer
    filterset_class = EntradaEstoqueFilter
    search_fields = (
        "veiculo__placa",
        "veiculo__versao",
        "veiculo__modelo__nome",
        "veiculo__modelo__marca__nome",
    )
    ordering_fields = (
        "data_entrada",
        "data_saida",
        "situacao",
        "preco_anunciado",
        "valor_aquisicao",
    )
    ordering = ("-data_entrada", "-pk")

    def get_permissions(self):
        if getattr(self, "action", None) == "alterar_situacao":
            return [CanChangeStockEntryStatus()]
        return super().get_permissions()

    @action(detail=True, methods=("post",), url_path="situacao")
    def alterar_situacao(self, request, pk=None):
        payload = AlterarSituacaoEntradaSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                entrada = alterar_situacao_entrada(
                    self.get_object().pk,
                    payload.validated_data["situacao"],
                    responsavel=request.user,
                    motivo=payload.validated_data.get("motivo", ""),
                )
        except DjangoValidationError as exc:
            raise ValidationError(
                getattr(exc, "message_dict", exc.messages)
            ) from exc
        return Response(
            self.get_serializer(entrada).data,
            status=status.HTTP_200_OK,
        )


class MovimentacaoEstoqueViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = (DjangoModelPermissions,)
    queryset = MovimentacaoEstoque.objects.select_related(
        "entrada__veiculo", "responsavel"
    )
    serializer_class = MovimentacaoEstoqueSerializer
    filterset_fields = ("entrada", "situacao_anterior", "situacao_nova")
    ordering_fields = ("ocorrido_em",)
    ordering = ("-ocorrido_em", "-pk")
