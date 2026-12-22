from django.contrib import admin

from auditoria.admin import AuditedModelAdminMixin
from .models import (
    EntradaEstoque,
    Marca,
    Modelo,
    MovimentacaoEstoque,
    Veiculo,
)


@admin.register(Marca)
class MarcaAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = ["nome"]
    search_fields = ["nome"]


@admin.register(Modelo)
class ModeloAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = ["nome", "marca"]
    list_filter = ["marca"]
    list_select_related = ["marca"]
    search_fields = ["nome", "marca__nome"]
    autocomplete_fields = ["marca"]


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
    readonly_fields = (
        "codigo_interno",
        "criado_em",
        "atualizado_em",
        "data_venda",
        "valor_venda",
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
            "Venda legada (somente leitura)",
            {"fields": ["data_venda", "valor_venda"],},
        ),
        (
            "Controle",
            {"fields": ["criado_em", "atualizado_em"],},
        ),
    ]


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
            fields.extend(
                ("veiculo", "data_entrada", "valor_aquisicao", "origem")
            )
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
