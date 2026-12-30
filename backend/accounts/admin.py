from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.db import transaction

from axes.admin import (
    AccessAttemptAdmin as AxesAccessAttemptAdmin,
    AccessFailureLogAdmin as AxesAccessFailureLogAdmin,
    AccessLogAdmin as AxesAccessLogAdmin,
)
from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from auditoria.admin import AuditedModelAdminMixin
from .models import RegistroDesbloqueioAcesso, User

admin.site.unregister(Group)
admin.site.unregister(AccessAttempt)
admin.site.unregister(AccessFailureLog)
admin.site.unregister(AccessLog)


@admin.register(User)
class EmployeeAdmin(AuditedModelAdminMixin, UserAdmin):
    list_display = ("username", "full_name", "is_active", "is_staff")
    search_fields = ("username", "full_name")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Funcionário", {"fields": ("full_name", "email")}),
        (
            "Permissões",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        ("Datas importantes", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "username",
                    "full_name",
                    "email",
                    "password1",
                    "password2",
                    "is_active",
                    "is_staff",
                    "groups",
                ),
            },
        ),
    )


@admin.register(Group)
class AuditedGroupAdmin(AuditedModelAdminMixin, GroupAdmin):
    pass


@admin.register(AccessAttempt)
class AcessoTentativaAdmin(AxesAccessAttemptAdmin):
    actions = ("desbloquear_combinacoes_selecionadas",)

    @admin.action(
        description="Desbloquear as combinações usuário + IP selecionadas",
        permissions=["change"],
    )
    def desbloquear_combinacoes_selecionadas(self, request, queryset):
        combinacoes = queryset.values_list("username", "ip_address").distinct()
        desbloqueios = 0

        with transaction.atomic():
            for usuario_username, ip_address in combinacoes:
                tentativas = AccessAttempt.objects.filter(
                    username=usuario_username,
                    ip_address=ip_address,
                )
                quantidade = tentativas.count()
                if not quantidade:
                    continue

                administrador = request.user
                administrador_username = administrador.get_username()
                administrador_nome = (
                    getattr(administrador, "full_name", "")
                    or administrador_username
                )
                RegistroDesbloqueioAcesso.objects.create(
                    administrador=administrador,
                    administrador_username=administrador_username,
                    administrador_nome=administrador_nome,
                    usuario_username=usuario_username or "",
                    ip_address=ip_address,
                    tentativas_removidas=quantidade,
                )
                tentativas.delete()
                desbloqueios += 1

        self.message_user(
            request,
            f"{desbloqueios} combinação(ões) de acesso desbloqueada(s).",
        )

    def has_change_permission(self, request, obj=None):
        return (
            obj is None
            and request.user.has_perm("axes.change_accessattempt")
        )

    def has_delete_permission(self, request, obj=None):
        return False


class RegistroAcessoSomenteLeituraMixin:
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AccessFailureLog)
class FalhaAcessoAdmin(
    RegistroAcessoSomenteLeituraMixin,
    AxesAccessFailureLogAdmin,
):
    pass


@admin.register(AccessLog)
class RegistroAcessoAdmin(RegistroAcessoSomenteLeituraMixin, AxesAccessLogAdmin):
    pass


@admin.register(RegistroDesbloqueioAcesso)
class RegistroDesbloqueioAcessoAdmin(admin.ModelAdmin):
    list_display = (
        "criado_em",
        "administrador_username",
        "usuario_username",
        "ip_address",
        "tentativas_removidas",
    )
    list_filter = ("criado_em",)
    search_fields = (
        "administrador_username",
        "administrador_nome",
        "usuario_username",
        "ip_address",
    )
    readonly_fields = (
        "administrador",
        "administrador_username",
        "administrador_nome",
        "usuario_username",
        "ip_address",
        "tentativas_removidas",
        "criado_em",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
