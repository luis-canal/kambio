from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F, ProtectedError, Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, DjangoModelPermissions
from rest_framework.response import Response

from auditoria.models import RegistroAuditoria
from auditoria.services import record_change, snapshot
from clientes.models import (
    Cliente,
    ContatoCliente,
    EnderecoCliente,
    InteracaoCliente,
    OrigemContato,
    PerfilRelacionamento,
    TipoInteracao,
)
from clientes.queries import anotar_ultima_interacao

from .filters import (
    ClienteFilter,
    ContatoClienteFilter,
    EnderecoClienteFilter,
    InteracaoClienteFilter,
)
from .serializers import (
    ClienteDetalheSerializer,
    ClienteEscritaSerializer,
    ClienteResumoSerializer,
    ContatoClienteSerializer,
    EnderecoClienteSerializer,
    InteracaoClienteSerializer,
    OrigemContatoSerializer,
    PerfilRelacionamentoSerializer,
    TipoInteracaoSerializer,
)


class BloquearExclusaoFisica(BasePermission):
    def has_permission(self, request, view):
        return False


class PermissoesModeloCliente(DjangoModelPermissions):
    perms_map = {
        **DjangoModelPermissions.perms_map,
        "GET": ["%(app_label)s.view_%(model_name)s"],
        "HEAD": ["%(app_label)s.view_%(model_name)s"],
        "OPTIONS": ["%(app_label)s.view_%(model_name)s"],
    }


class BuscaClienteFilter(filters.SearchFilter):
    def filter_queryset(self, request, queryset, view):
        queryset_base = queryset
        queryset_busca = super().filter_queryset(request, queryset, view)
        termo = request.query_params.get(self.search_param, "")
        documento = Cliente.normalizar_documento(termo)
        if not documento or documento == termo:
            return queryset_busca

        return queryset_base.filter(
            Q(pk__in=queryset_busca.values("pk"))
            | Q(documento__icontains=documento)
        ).distinct()


class AuditedModelViewSet(viewsets.ModelViewSet):
    permission_classes = (PermissoesModeloCliente,)

    def get_permissions(self):
        permissoes = super().get_permissions()
        if (
            self.action == "destroy"
            and getattr(self, "bloquear_exclusao", False)
        ):
            permissoes.append(BloquearExclusaoFisica())
        return permissoes

    @staticmethod
    def salvar_com_validacao(serializer):
        try:
            return serializer.save()
        except DjangoValidationError as erro:
            raise ValidationError(
                getattr(erro, "message_dict", erro.messages)
            ) from erro

    def perform_create(self, serializer):
        with transaction.atomic():
            instancia = self.salvar_com_validacao(serializer)
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.CRIACAO,
            )

    def perform_update(self, serializer):
        antes = snapshot(serializer.instance)
        with transaction.atomic():
            instancia = self.salvar_com_validacao(serializer)
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.ALTERACAO,
                before=antes,
            )

    def perform_destroy(self, instancia):
        antes = snapshot(instancia)
        with transaction.atomic():
            try:
                instancia.delete()
            except DjangoValidationError as erro:
                raise ValidationError(
                    getattr(erro, "message_dict", erro.messages)
                ) from erro
            except ProtectedError as erro:
                raise ValidationError(
                    "O registro está associado a outros dados e não pode ser excluído."
                ) from erro
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.EXCLUSAO,
                before=antes,
            )


class ClienteViewSet(AuditedModelViewSet):
    queryset = Cliente.objects.all()
    serializer_class = ClienteEscritaSerializer
    filterset_class = ClienteFilter
    filter_backends = (
        DjangoFilterBackend,
        BuscaClienteFilter,
        filters.OrderingFilter,
    )
    search_fields = (
        "nome",
        "nome_fantasia",
        "documento",
        "contatos__valor",
    )
    ordering_fields = (
        "nome",
        "tipo_pessoa",
        "criado_em",
        "ultimo_contato_data_hora",
        "proximo_contato_data_hora",
    )
    ordering = ("nome", "pk")
    bloquear_exclusao = True

    def get_queryset(self):
        queryset = super().get_queryset()
        queryset = queryset.select_related("origem_contato", "endereco")
        queryset = queryset.prefetch_related(
            "perfis",
            "contatos",
            "interacoes__tipo",
            "interacoes__responsavel",
        )
        return anotar_ultima_interacao(queryset)

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ClienteDetalheSerializer
        if self.action in ("list", "acompanhamento"):
            return ClienteResumoSerializer
        return ClienteEscritaSerializer

    @staticmethod
    def _perfis_vinculados(instancia):
        return list(
            instancia.perfis.order_by("pk").values_list("pk", flat=True)
        )

    def perform_create(self, serializer):
        with transaction.atomic():
            instancia = self.salvar_com_validacao(serializer)
            perfis = self._perfis_vinculados(instancia)
            extras = (
                {"perfis": {"before": [], "after": perfis}}
                if perfis
                else None
            )
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.CRIACAO,
                extra_changes=extras,
            )

    def perform_update(self, serializer):
        instancia_anterior = serializer.instance
        antes = snapshot(instancia_anterior)
        perfis_antes = self._perfis_vinculados(instancia_anterior)
        with transaction.atomic():
            instancia = self.salvar_com_validacao(serializer)
            perfis_depois = self._perfis_vinculados(instancia)
            extras = None
            if perfis_antes != perfis_depois:
                extras = {
                    "perfis": {
                        "before": perfis_antes,
                        "after": perfis_depois,
                    }
                }
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.ALTERACAO,
                before=antes,
                extra_changes=extras,
            )

    @action(detail=False, methods=("get",), url_path="acompanhamento")
    def acompanhamento(self, request):
        clientes = self.filter_queryset(
            self.get_queryset().filter(ativo=True)
        ).order_by(
            F("proximo_contato_data_hora").asc(nulls_last=True),
            "nome",
            "pk",
        )
        pagina = self.paginate_queryset(clientes)
        if pagina is not None:
            dados = self.get_serializer(pagina, many=True).data
            return self.get_paginated_response(dados)
        return Response(self.get_serializer(clientes, many=True).data)


class ContatoClienteViewSet(AuditedModelViewSet):
    queryset = ContatoCliente.objects.select_related("cliente")
    serializer_class = ContatoClienteSerializer
    filterset_class = ContatoClienteFilter
    search_fields = ("valor", "cliente__nome")
    ordering_fields = ("id", "tipo", "principal")
    ordering = ("cliente__nome", "-principal", "pk")

    @staticmethod
    def _capturar_contatos(cliente_id):
        return {
            contato.pk: (contato, snapshot(contato))
            for contato in ContatoCliente.objects.filter(cliente_id=cliente_id)
        }

    def _auditar_contatos_alterados(
        self,
        cliente_id,
        contatos_antes,
        contato_alvo_id,
    ):
        contatos_depois = {
            contato.pk: contato
            for contato in ContatoCliente.objects.filter(
                cliente_id=cliente_id
            )
        }
        for contato_id, (contato_anterior, estado_anterior) in (
            contatos_antes.items()
        ):
            if contato_id == contato_alvo_id:
                continue
            contato_atual = contatos_depois.get(contato_id)
            if contato_atual is None:
                record_change(
                    self.request.user,
                    contato_anterior,
                    RegistroAuditoria.Acao.EXCLUSAO,
                    before=estado_anterior,
                )
            elif estado_anterior != snapshot(contato_atual):
                record_change(
                    self.request.user,
                    contato_atual,
                    RegistroAuditoria.Acao.ALTERACAO,
                    before=estado_anterior,
                )

    def perform_create(self, serializer):
        cliente_id = serializer.validated_data["cliente"].pk
        contatos_antes = self._capturar_contatos(cliente_id)
        with transaction.atomic():
            contato = self.salvar_com_validacao(serializer)
            record_change(
                self.request.user,
                contato,
                RegistroAuditoria.Acao.CRIACAO,
            )
            self._auditar_contatos_alterados(
                cliente_id,
                contatos_antes,
                contato.pk,
            )

    def perform_update(self, serializer):
        contato_anterior = serializer.instance
        cliente_id = contato_anterior.cliente_id
        contato_alvo_id = contato_anterior.pk
        contatos_antes = self._capturar_contatos(cliente_id)
        estado_anterior = snapshot(contato_anterior)
        with transaction.atomic():
            contato = self.salvar_com_validacao(serializer)
            record_change(
                self.request.user,
                contato,
                RegistroAuditoria.Acao.ALTERACAO,
                before=estado_anterior,
            )
            self._auditar_contatos_alterados(
                cliente_id,
                contatos_antes,
                contato_alvo_id,
            )

    def perform_destroy(self, instancia):
        cliente_id = instancia.cliente_id
        contato_alvo_id = instancia.pk
        contatos_antes = self._capturar_contatos(cliente_id)
        estado_anterior = snapshot(instancia)
        with transaction.atomic():
            try:
                instancia.delete()
            except DjangoValidationError as erro:
                raise ValidationError(
                    getattr(erro, "message_dict", erro.messages)
                ) from erro
            record_change(
                self.request.user,
                instancia,
                RegistroAuditoria.Acao.EXCLUSAO,
                before=estado_anterior,
            )
            self._auditar_contatos_alterados(
                cliente_id,
                contatos_antes,
                contato_alvo_id,
            )


class EnderecoClienteViewSet(AuditedModelViewSet):
    queryset = EnderecoCliente.objects.select_related("cliente")
    serializer_class = EnderecoClienteSerializer
    filterset_class = EnderecoClienteFilter
    search_fields = ("rua", "bairro", "cidade", "cliente__nome")
    ordering_fields = ("cidade", "estado", "cliente__nome")
    ordering = ("cliente__nome", "pk")


class InteracaoClienteViewSet(AuditedModelViewSet):
    queryset = InteracaoCliente.objects.select_related(
        "cliente",
        "tipo",
        "responsavel",
    )
    serializer_class = InteracaoClienteSerializer
    filterset_class = InteracaoClienteFilter
    search_fields = (
        "cliente__nome",
        "tipo__nome",
        "responsavel__full_name",
        "descricao",
    )
    ordering_fields = (
        "data_hora",
        "proximo_contato",
        "cliente__nome",
    )
    ordering = ("-data_hora", "-pk")


class PerfilRelacionamentoViewSet(AuditedModelViewSet):
    queryset = PerfilRelacionamento.objects.all()
    serializer_class = PerfilRelacionamentoSerializer
    filterset_fields = ("ativo",)
    search_fields = ("nome", "descricao")
    ordering_fields = ("nome", "id")
    ordering = ("nome", "pk")
    bloquear_exclusao = True


class OrigemContatoViewSet(AuditedModelViewSet):
    queryset = OrigemContato.objects.all()
    serializer_class = OrigemContatoSerializer
    filterset_fields = ("ativo",)
    search_fields = ("nome",)
    ordering_fields = ("nome", "id")
    ordering = ("nome", "pk")
    bloquear_exclusao = True


class TipoInteracaoViewSet(AuditedModelViewSet):
    queryset = TipoInteracao.objects.all()
    serializer_class = TipoInteracaoSerializer
    filterset_fields = ("ativo",)
    search_fields = ("nome",)
    ordering_fields = ("nome", "id")
    ordering = ("nome", "pk")
    bloquear_exclusao = True
