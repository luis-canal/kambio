from django.db import transaction
from django.db.models import ProtectedError
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import DjangoModelPermissions

from auditoria.models import RegistroAuditoria
from auditoria.services import record_change, snapshot
from estoque.models import Marca, Modelo, Veiculo

from .filters import ModeloFilter, VeiculoFilter
from .serializers import MarcaSerializer, ModeloSerializer, VeiculoSerializer


class StockModelViewSet(viewsets.ModelViewSet):
    permission_classes = (DjangoModelPermissions,)
    ordering_fields = ()
    ordering = ("pk",)

    def _check_vehicle_permissions(self):
        if self.get_queryset().model is not Veiculo:
            return
        if self.request.method not in ("POST", "PUT", "PATCH"):
            return
        permissions = {
            "situacao": "estoque.change_vehicle_status",
            "preco_anunciado": "estoque.change_vehicle_price",
        }
        for field, permission in permissions.items():
            if field in self.request.data and not self.request.user.has_perm(
                permission
            ):
                raise PermissionDenied(
                    f"Você não tem permissão para alterar {field}."
                )

    def check_permissions(self, request):
        super().check_permissions(request)
        self._check_vehicle_permissions()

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
                instance.delete()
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


class ModeloViewSet(StockModelViewSet):
    queryset = Modelo.objects.select_related("marca")
    serializer_class = ModeloSerializer
    filterset_class = ModeloFilter
    search_fields = ("nome", "marca__nome")
    ordering_fields = ("nome", "marca__nome", "id")
    ordering = ("marca__nome", "nome")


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
        "preco_anunciado",
    )
    ordering = ("-criado_em",)
