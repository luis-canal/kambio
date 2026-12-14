from django.contrib import admin

from auditoria.admin import AuditedModelAdminMixin
from .models import Marca, Modelo, Veiculo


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
        "placa",
        "modelo",
        "versao",
        "ano_modelo",
        "cor",
        "quilometragem",
        "preco_anunciado",
        "situacao",
    ]
    list_filter = ["situacao", "modelo__marca"]
    list_select_related = ["modelo__marca"]
    search_fields = ["placa"]
    autocomplete_fields = ["modelo"]
    readonly_fields = ["criado_em", "atualizado_em"]

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if not request.user.has_perm("estoque.change_vehicle_status"):
            fields.append("situacao")
        if not request.user.has_perm("estoque.change_vehicle_price"):
            fields.append("preco_anunciado")
        return tuple(fields)

    fieldsets = [
        ("Identificação", {
            "fields": ["placa", "modelo", "versao", "chassi", "renavam"],
        }),
        ("Características", {
            "fields": [
                "ano_fabricacao",
                "ano_modelo",
                "cor",
                "combustivel",
                "cambio",
                "quilometragem",
                "observacoes",
            ],
        }),
        ("Aquisição e venda", {
            "fields": [
                "situacao",
                "data_entrada",
                "valor_entrada",
                "preco_anunciado",
                "data_venda",
                "valor_venda",
            ],
        }),
        ("Controle", {
            "fields": ["criado_em", "atualizado_em"],
        }),
    ]