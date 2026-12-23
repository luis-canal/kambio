from django.contrib import admin
from django.core.exceptions import ValidationError

from auditoria.admin import AuditedModelAdminMixin
from .models import (
    EntradaEstoque,
    HistoricoQuilometragem,
    Marca,
    Modelo,
    MovimentacaoEstoque,
    Veiculo,
)
from .services import validar_exclusao_veiculo_sem_operacoes


@admin.register(Marca)
class MarcaAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = ["nome", "ativo"]
    list_filter = ["ativo"]
    search_fields = ["nome"]

    def has_delete_permission(self, request, obj=None):
        return False

    def get_search_results(self, request, queryset, search_term):
        queryset, may_have_duplicates = super().get_search_results(
            request, queryset, search_term
        )
        if "term" in request.GET:
            queryset = queryset.filter(ativo=True)
        return queryset, may_have_duplicates


@admin.register(Modelo)
class ModeloAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = ["nome", "marca", "ativo"]
    list_filter = ["marca", "ativo"]
    list_select_related = ["marca"]
    search_fields = ["nome", "marca__nome"]
    autocomplete_fields = ["marca"]

    def has_delete_permission(self, request, obj=None):
        return False

    def get_search_results(self, request, queryset, search_term):
        queryset, may_have_duplicates = super().get_search_results(
            request, queryset, search_term
        )
        if "term" in request.GET:
            queryset = queryset.filter(ativo=True, marca__ativo=True)
        return queryset, may_have_duplicates


class HistoricoQuilometragemInline(admin.TabularInline):
    model = HistoricoQuilometragem
    extra = 0
    can_delete = False
    readonly_fields = (
        "quilometragem",
        "registrado_em",
        "responsavel",
        "motivo",
    )

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Veiculo)
class VeiculoAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = [
        "codigo_interno",
        "placa",
        "modelo",
        "versao",
        "tipo",
        "ano_modelo",
    ]
    list_filter = ["tipo", "modelo__marca"]
    list_select_related = ["modelo__marca"]
    search_fields = ["placa", "chassi", "renavam"]
    autocomplete_fields = ["modelo"]
    inlines = [HistoricoQuilometragemInline]
    readonly_fields = (
        "codigo_interno",
        "criado_em",
        "atualizado_em",
    )
    fieldsets = [
        (
            "Identificação",
            {
                "fields": [
                    "codigo_interno",
                    "tipo",
                    "placa",
                    "modelo",
                    "versao",
                    "chassi",
                    "renavam",
                ],
            },
        ),
        (
            "Características",
            {
                "fields": [
                    "ano_fabricacao",
                    "ano_modelo",
                    "cor",
                    "combustivel",
                    "cambio",
                    "quilometragem",
                    "observacoes",
                ],
            },
        ),
        (
            "Controle",
            {"fields": ["criado_em", "atualizado_em"],},
        ),
    ]

    def save_model(self, request, obj, form, change):
        anterior = None
        if change:
            anterior = Veiculo.objects.get(pk=obj.pk).quilometragem
            if (
                anterior is not None
                and obj.quilometragem is not None
                and obj.quilometragem < anterior
            ):
                raise ValidationError(
                    "A quilometragem não pode ser menor que a medição anterior."
                )
        super().save_model(request, obj, form, change)
        if obj.quilometragem is not None and (
            not change or anterior != obj.quilometragem
        ):
            medicao = obj.historico_quilometragem.order_by("-pk").first()
            if medicao is not None:
                medicao.responsavel = request.user
                medicao.motivo = (
                    "Medição inicial do cadastro."
                    if not change
                    else "Atualização manual no admin."
                )
                medicao.save(update_fields=("responsavel", "motivo"))

    def has_delete_permission(self, request, obj=None):
        if (
            obj is None
            or not super().has_delete_permission(request, obj)
            or not request.user.has_perm(
                "estoque.delete_vehicle_without_operations"
            )
        ):
            return False
        return not obj.entradas_estoque.exists()

    def delete_model(self, request, obj):
        validar_exclusao_veiculo_sem_operacoes(obj)
        super().delete_model(request, obj)


@admin.register(EntradaEstoque)
class EntradaEstoqueAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = (
        "veiculo",
        "data_entrada",
        "valor_aquisicao",
        "origem",
        "situacao",
        "encerrada",
    )
    list_filter = ("situacao", "encerrada", "origem")
    list_select_related = ("veiculo__modelo__marca",)
    search_fields = (
        "veiculo__placa",
        "veiculo__modelo__nome",
        "veiculo__modelo__marca__nome",
    )
    autocomplete_fields = ("veiculo",)
    readonly_fields = (
        "situacao",
        "valor_aquisicao",
        "encerrada",
        "data_saida",
        "criada_em",
        "atualizada_em",
    )

    fieldsets = [
        ("Ciclo de estoque", {
            "fields": [
                "veiculo",
                "data_entrada",
                "valor_aquisicao",
                "origem",
                "observacoes",
                "preco_anunciado",
                "situacao",
                "encerrada",
                "data_saida",
            ],
        }),
        ("Controle", {"fields": ["criada_em", "atualizada_em"],}),
    ]

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if not request.user.has_perm("estoque.change_stock_entry_price"):
            fields.append("preco_anunciado")
        if obj:
            fields.extend(("veiculo", "data_entrada", "origem"))
        return tuple(fields)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            MovimentacaoEstoque.objects.create(
                entrada=obj,
                situacao_nova=obj.situacao,
                responsavel=request.user,
                motivo="Entrada criada no admin.",
            )


@admin.register(MovimentacaoEstoque)
class MovimentacaoEstoqueAdmin(admin.ModelAdmin):
    list_display = (
        "ocorrido_em",
        "entrada",
        "situacao_anterior",
        "situacao_nova",
        "responsavel",
    )
    list_filter = ("situacao_nova", "ocorrido_em")
    list_select_related = ("entrada__veiculo", "responsavel")
    search_fields = ("entrada__veiculo__placa", "motivo")
    readonly_fields = (
        "entrada",
        "situacao_anterior",
        "situacao_nova",
        "ocorrido_em",
        "responsavel",
        "motivo",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
