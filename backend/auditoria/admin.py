from django.contrib import admin

from .models import RegistroAuditoria
from .services import record_change, snapshot


class AuditedModelAdminMixin:
    def save_model(self, request, obj, form, change):
        before = None
        if change:
            old_obj = obj.__class__._default_manager.get(pk=obj.pk)
            before = snapshot(old_obj)
        super().save_model(request, obj, form, change)
        action = "update" if change else "create"
        record_change(request.user, obj, action, before=before)

    def save_related(self, request, form, formsets, change):
        obj = form.instance
        relation_name = None
        if obj._meta.label == "accounts.User":
            relation_name = "groups"
        elif obj._meta.label == "auth.Group":
            relation_name = "permissions"
        old_related = (
            list(
                getattr(obj, relation_name).values_list("pk", flat=True)
            )
            if relation_name
            else []
        )
        super().save_related(request, form, formsets, change)
        if relation_name:
            new_related = list(
                getattr(obj, relation_name).values_list("pk", flat=True)
            )
            if old_related != new_related:
                record_change(
                    request.user,
                    obj,
                    "update",
                    before=snapshot(obj),
                    extra_changes={
                        relation_name: {
                            "before": old_related,
                            "after": new_related,
                        }
                    },
                )

    def delete_model(self, request, obj):
        before = snapshot(obj)
        super().delete_model(request, obj)
        record_change(
            request.user, obj, "delete", before=before
        )

    def delete_queryset(self, request, queryset):
        objects = list(queryset)
        snapshots = [(obj, snapshot(obj)) for obj in objects]
        super().delete_queryset(request, queryset)
        for obj, before in snapshots:
            record_change(request.user, obj, "delete", before=before)


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = (
        "criado_em",
        "responsavel_username",
        "acao",
        "entidade",
        "identificador",
    )
    list_filter = ("acao", "entidade", "criado_em")
    search_fields = ("responsavel_username", "responsavel_nome", "identificador")
    readonly_fields = (
        "responsavel",
        "responsavel_username",
        "responsavel_nome",
        "entidade",
        "identificador",
        "acao",
        "alteracoes",
        "criado_em",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
