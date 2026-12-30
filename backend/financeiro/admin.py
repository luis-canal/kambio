from django.contrib import admin

from auditoria.admin import AuditedModelAdminMixin

from .models import (
    AlocacaoMovimentacao,
    AnexoFinanceiro,
    CategoriaFinanceira,
    ContaFinanceira,
    FechamentoFinanceiro,
    MovimentacaoCaixa,
    ParcelaFinanceira,
    TituloFinanceiro,
    TransferenciaConta,
)


@admin.register(CategoriaFinanceira)
class CategoriaFinanceiraAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = ("nome", "natureza", "categoria_pai", "ativa")
    list_filter = ("natureza", "ativa")
    search_fields = ("nome", "categoria_pai__nome")
    autocomplete_fields = ("categoria_pai",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ContaFinanceira)
class ContaFinanceiraAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = (
        "nome",
        "tipo",
        "saldo_inicial",
        "data_saldo_inicial",
        "ativa",
    )
    list_filter = ("tipo", "ativa")
    search_fields = ("nome",)
    readonly_fields = ("criada_em",)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj and obj.movimentacoes.exists():
            fields.extend(("saldo_inicial", "data_saldo_inicial"))
        return tuple(fields)

    def has_delete_permission(self, request, obj=None):
        return False


class FinanceiroSomenteLeituraAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_view_permission(self, request, obj=None):
        return True

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TituloFinanceiro)
class TituloFinanceiroAdmin(FinanceiroSomenteLeituraAdmin):
    list_display = (
        "descricao",
        "natureza",
        "categoria",
        "valor",
        "data_competencia",
    )
    list_filter = ("natureza", "categoria__natureza", "data_competencia")
    list_select_related = ("categoria", "cliente", "veiculo")
    search_fields = ("descricao", "cliente__nome", "veiculo__placa")


@admin.register(ParcelaFinanceira)
class ParcelaFinanceiraAdmin(FinanceiroSomenteLeituraAdmin):
    list_display = ("titulo", "numero", "valor", "data_vencimento", "situacao")
    list_filter = ("data_vencimento",)
    list_select_related = ("titulo",)
    search_fields = ("titulo__descricao",)


@admin.register(MovimentacaoCaixa)
class MovimentacaoCaixaAdmin(FinanceiroSomenteLeituraAdmin):
    list_display = (
        "data",
        "tipo",
        "valor",
        "conta",
        "forma_pagamento",
        "responsavel",
    )
    list_filter = ("tipo", "forma_pagamento", "data", "transferencia")
    list_select_related = ("conta", "responsavel", "transferencia")


@admin.register(AlocacaoMovimentacao)
class AlocacaoMovimentacaoAdmin(FinanceiroSomenteLeituraAdmin):
    list_display = ("movimentacao", "parcela", "valor")
    list_select_related = ("movimentacao", "parcela__titulo")
    search_fields = ("parcela__titulo__descricao",)


@admin.register(TransferenciaConta)
class TransferenciaContaAdmin(FinanceiroSomenteLeituraAdmin):
    list_display = (
        "data",
        "conta_origem",
        "conta_destino",
        "valor",
        "responsavel",
    )
    list_filter = ("data",)
    list_select_related = ("conta_origem", "conta_destino", "responsavel")


@admin.register(FechamentoFinanceiro)
class FechamentoFinanceiroAdmin(FinanceiroSomenteLeituraAdmin):
    list_display = ("ano", "mes", "fechado_em", "fechado_por", "reaberto_em")
    list_filter = ("ano", "mes")
    list_select_related = ("fechado_por", "reaberto_por")


@admin.register(AnexoFinanceiro)
class AnexoFinanceiroAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = ("nome", "titulo", "movimentacao", "enviado_por", "enviado_em")
    list_filter = ("enviado_em",)
    list_select_related = ("titulo", "movimentacao", "enviado_por")
    search_fields = ("nome",)
    readonly_fields = ("enviado_por", "enviado_em")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.enviado_por = request.user
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return False
