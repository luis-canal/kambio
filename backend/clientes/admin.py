from datetime import timedelta

from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import F, OuterRef, Q, Subquery
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone

from auditoria.admin import AuditedModelAdminMixin
from auditoria.models import RegistroAuditoria
from auditoria.services import record_change, snapshot

from .models import (
    Cliente,
    ContatoCliente,
    EnderecoCliente,
    InteracaoCliente,
    OrigemContato,
    PerfilRelacionamento,
    TipoInteracao,
    VinculoPerfilCliente,
)


def anotar_ultima_interacao(queryset):
    ultima_interacao = InteracaoCliente.objects.filter(
        cliente_id=OuterRef("pk")
    ).order_by("-data_hora", "-pk")
    return queryset.annotate(
        ultimo_contato_data_hora=Subquery(
            ultima_interacao.values("data_hora")[:1]
        ),
        proximo_contato_data_hora=Subquery(
            ultima_interacao.values("proximo_contato")[:1]
        ),
        responsavel_ultimo_contato_id=Subquery(
            ultima_interacao.values("responsavel_id")[:1]
        ),
        responsavel_ultimo_contato_nome=Subquery(
            ultima_interacao.values("responsavel__full_name")[:1]
        ),
    )


class ClienteAdminForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = (
            "tipo_pessoa",
            "nome",
            "nome_fantasia",
            "documento",
            "data_nascimento",
            "observacoes",
            "origem_contato",
            "ativo",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        origens = OrigemContato.objects.filter(ativo=True)
        if self.instance.pk and self.instance.origem_contato_id:
            origens = OrigemContato.objects.filter(
                Q(ativo=True) | Q(pk=self.instance.origem_contato_id)
            )
        self.fields["origem_contato"].queryset = origens


class VinculoPerfilClienteInlineForm(forms.ModelForm):
    class Meta:
        model = VinculoPerfilCliente
        fields = ("perfil",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        perfis = PerfilRelacionamento.objects.filter(ativo=True)
        if self.instance.pk and self.instance.perfil_id:
            perfis = PerfilRelacionamento.objects.filter(
                Q(ativo=True) | Q(pk=self.instance.perfil_id)
            )
        self.fields["perfil"].queryset = perfis


class InteracaoClienteInlineForm(forms.ModelForm):
    class Meta:
        model = InteracaoCliente
        fields = (
            "tipo",
            "data_hora",
            "responsavel",
            "descricao",
            "proximo_contato",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tipos = TipoInteracao.objects.filter(ativo=True)
        if self.instance.pk and self.instance.tipo_id:
            tipos = TipoInteracao.objects.filter(
                Q(ativo=True) | Q(pk=self.instance.tipo_id)
            )
        self.fields["tipo"].queryset = tipos


class AcompanhamentoFiltroForm(forms.Form):
    busca = forms.CharField(
        label="Pesquisar cliente",
        required=False,
        max_length=150,
    )
    responsavel = forms.ModelChoiceField(
        label="Responsável",
        required=False,
        queryset=get_user_model()._default_manager.order_by(
            "full_name", "username"
        ),
    )
    ultimo_contato_de = forms.DateField(
        label="Último contato a partir de",
        required=False,
        input_formats=("%Y-%m-%d",),
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    ultimo_contato_ate = forms.DateField(
        label="Último contato até",
        required=False,
        input_formats=("%Y-%m-%d",),
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def clean(self):
        dados = super().clean()
        inicio = dados.get("ultimo_contato_de")
        fim = dados.get("ultimo_contato_ate")
        if inicio and fim and inicio > fim:
            self.add_error(
                "ultimo_contato_ate",
                "A data final deve ser igual ou posterior à data inicial.",
            )
        return dados


class ResponsavelUltimaInteracaoFilter(admin.SimpleListFilter):
    title = "responsável pelo último contato"
    parameter_name = "responsavel_ultimo_contato"

    def lookups(self, request, model_admin):
        funcionarios = get_user_model()._default_manager.order_by(
            "full_name", "username"
        )
        opcoes = [
            (str(funcionario.pk), funcionario.full_name or funcionario.username)
            for funcionario in funcionarios
        ]
        return [("sem_responsavel", "Sem responsável definido"), *opcoes]

    def queryset(self, request, queryset):
        if self.value() == "sem_responsavel":
            return queryset.filter(responsavel_ultimo_contato_id__isnull=True)
        if self.value():
            return queryset.filter(
                responsavel_ultimo_contato_id=self.value()
            )
        return queryset


class DataUltimoContatoFilter(admin.SimpleListFilter):
    title = "data do último contato"
    parameter_name = "data_ultimo_contato"

    def lookups(self, request, model_admin):
        return (
            ("sem_contato", "Sem contato registrado"),
            ("7_dias", "Últimos 7 dias"),
            ("30_dias", "Últimos 30 dias"),
            ("90_dias", "Últimos 90 dias"),
            ("mais_90_dias", "Há mais de 90 dias"),
        )

    def queryset(self, request, queryset):
        if self.value() == "sem_contato":
            return queryset.filter(ultimo_contato_data_hora__isnull=True)

        dias = {
            "7_dias": 7,
            "30_dias": 30,
            "90_dias": 90,
        }.get(self.value())
        if dias:
            return queryset.filter(
                ultimo_contato_data_hora__gte=(
                    timezone.now() - timedelta(days=dias)
                )
            )
        if self.value() == "mais_90_dias":
            return queryset.filter(
                ultimo_contato_data_hora__lt=(
                    timezone.now() - timedelta(days=90)
                )
            )
        return queryset


class EnderecoClienteInline(admin.StackedInline):
    model = EnderecoCliente
    extra = 1
    max_num = 1


class ContatoClienteInline(admin.TabularInline):
    model = ContatoCliente
    fields = ("tipo", "valor", "descricao", "principal")
    extra = 1


class VinculoPerfilClienteInline(admin.TabularInline):
    model = VinculoPerfilCliente
    form = VinculoPerfilClienteInlineForm
    fields = ("perfil", "criado_em")
    readonly_fields = ("criado_em",)
    extra = 1
    verbose_name = "perfil de relacionamento"
    verbose_name_plural = "perfis de relacionamento"


class InteracaoClienteInline(admin.TabularInline):
    model = InteracaoCliente
    form = InteracaoClienteInlineForm
    fields = (
        "tipo",
        "data_hora",
        "responsavel",
        "descricao",
        "proximo_contato",
    )
    extra = 1


class CatalogoAtivoAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    list_display = ("nome", "ativo")
    list_filter = ("ativo",)
    search_fields = ("nome",)
    ordering = ("nome",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PerfilRelacionamento)
class PerfilRelacionamentoAdmin(CatalogoAtivoAdmin):
    list_display = ("nome", "descricao", "ativo")
    search_fields = ("nome", "descricao")


@admin.register(OrigemContato)
class OrigemContatoAdmin(CatalogoAtivoAdmin):
    pass


@admin.register(TipoInteracao)
class TipoInteracaoAdmin(CatalogoAtivoAdmin):
    pass


@admin.register(Cliente)
class ClienteAdmin(AuditedModelAdminMixin, admin.ModelAdmin):
    form = ClienteAdminForm
    list_display = (
        "nome",
        "tipo_pessoa",
        "documento",
        "perfis_resumo",
        "origem_contato",
        "ultimo_contato",
        "proximo_contato",
        "responsavel_ultimo_contato",
        "ativo",
    )
    list_filter = (
        "ativo",
        "tipo_pessoa",
        "perfis",
        "origem_contato",
        ("criado_em", admin.DateFieldListFilter),
        DataUltimoContatoFilter,
        ResponsavelUltimaInteracaoFilter,
    )
    search_fields = (
        "nome",
        "nome_fantasia",
        "documento",
        "contatos__valor",
    )
    list_select_related = ("origem_contato",)
    ordering = ("nome", "pk")
    list_per_page = 50
    readonly_fields = ("criado_em", "atualizado_em")
    inlines = (
        EnderecoClienteInline,
        ContatoClienteInline,
        VinculoPerfilClienteInline,
        InteracaoClienteInline,
    )
    change_list_template = "admin/clientes/cliente/change_list.html"
    acompanhamento_template = (
        "admin/clientes/cliente/acompanhamento.html"
    )
    fieldsets = (
        (
            "Identificação",
            {
                "fields": (
                    "tipo_pessoa",
                    "nome",
                    "nome_fantasia",
                    "documento",
                    "data_nascimento",
                )
            },
        ),
        (
            "Relacionamento",
            {"fields": ("origem_contato", "observacoes")},
        ),
        (
            "Controle",
            {"fields": ("ativo", "criado_em", "atualizado_em")},
        ),
    )

    def get_queryset(self, request):
        queryset = super().get_queryset(request).prefetch_related("perfis")
        return anotar_ultima_interacao(queryset)

    @admin.display(description="Perfis")
    def perfis_resumo(self, obj):
        return ", ".join(perfil.nome for perfil in obj.perfis.all()) or "—"

    @admin.display(
        description="Último contato",
        ordering="ultimo_contato_data_hora",
    )
    def ultimo_contato(self, obj):
        if not obj.ultimo_contato_data_hora:
            return "Não definido"
        return timezone.localtime(obj.ultimo_contato_data_hora).strftime(
            "%d/%m/%Y %H:%M"
        )

    @admin.display(
        description="Próximo contato",
        ordering="proximo_contato_data_hora",
    )
    def proximo_contato(self, obj):
        if not obj.proximo_contato_data_hora:
            return "Não definido"
        return timezone.localtime(obj.proximo_contato_data_hora).strftime(
            "%d/%m/%Y %H:%M"
        )

    @admin.display(
        description="Responsável",
        ordering="responsavel_ultimo_contato_nome",
    )
    def responsavel_ultimo_contato(self, obj):
        return obj.responsavel_ultimo_contato_nome or "Não definido"

    def get_urls(self):
        urls_personalizadas = [
            path(
                "acompanhamento/",
                self.admin_site.admin_view(self.acompanhamento_view),
                name="clientes_cliente_acompanhamento",
            )
        ]
        return urls_personalizadas + super().get_urls()

    def acompanhamento_view(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied

        formulario = AcompanhamentoFiltroForm(request.GET or None)
        clientes = anotar_ultima_interacao(
            Cliente.objects.filter(ativo=True)
        )
        if formulario.is_valid():
            dados = formulario.cleaned_data
            termo = dados["busca"].strip()
            if termo:
                clientes = clientes.filter(
                    Q(nome__icontains=termo)
                    | Q(nome_fantasia__icontains=termo)
                    | Q(documento__icontains=termo)
                    | Q(contatos__valor__icontains=termo)
                ).distinct()
            if dados["responsavel"]:
                clientes = clientes.filter(
                    responsavel_ultimo_contato_id=dados["responsavel"].pk
                )
            if dados["ultimo_contato_de"]:
                clientes = clientes.filter(
                    ultimo_contato_data_hora__date__gte=dados[
                        "ultimo_contato_de"
                    ]
                )
            if dados["ultimo_contato_ate"]:
                clientes = clientes.filter(
                    ultimo_contato_data_hora__date__lte=dados[
                        "ultimo_contato_ate"
                    ]
                )
        elif formulario.is_bound:
            clientes = clientes.none()

        clientes = clientes.order_by(
            F("proximo_contato_data_hora").asc(nulls_last=True),
            "nome",
            "pk",
        )
        pagina = Paginator(clientes, 50).get_page(
            request.GET.get("pagina")
        )
        for cliente in pagina.object_list:
            cliente.url_admin = reverse(
                "admin:clientes_cliente_change",
                args=(cliente.pk,),
            )

        parametros = request.GET.copy()
        parametros.pop("pagina", None)
        contexto = {
            **self.admin_site.each_context(request),
            "title": "Acompanhamento de clientes",
            "opts": self.model._meta,
            "formulario": formulario,
            "pagina": pagina,
            "filtros_url": parametros.urlencode(),
        }
        return TemplateResponse(
            request,
            self.acompanhamento_template,
            contexto,
        )

    def get_search_results(self, request, queryset, search_term):
        queryset_base = queryset
        queryset, pode_duplicar = super().get_search_results(
            request,
            queryset,
            search_term,
        )
        documento_normalizado = Cliente.normalizar_documento(search_term)
        if documento_normalizado and documento_normalizado != search_term:
            queryset |= queryset_base.filter(
                documento__icontains=documento_normalizado
            )
        return queryset, pode_duplicar

    def save_formset(self, request, form, formset, change):
        objetos_anteriores = {
            obj.pk: obj for obj in formset.get_queryset()
        }
        estados_anteriores = {
            pk: snapshot(obj) for pk, obj in objetos_anteriores.items()
        }
        super().save_formset(request, form, formset, change)

        objetos_atuais = {
            obj.pk: obj
            for obj in formset.model._default_manager.filter(
                cliente_id=form.instance.pk
            )
        }
        for pk, obj_anterior in objetos_anteriores.items():
            if pk not in objetos_atuais:
                record_change(
                    request.user,
                    obj_anterior,
                    RegistroAuditoria.Acao.EXCLUSAO,
                    before=estados_anteriores[pk],
                )
                continue
            obj_atual = objetos_atuais[pk]
            if estados_anteriores[pk] != snapshot(obj_atual):
                record_change(
                    request.user,
                    obj_atual,
                    RegistroAuditoria.Acao.ALTERACAO,
                    before=estados_anteriores[pk],
                )

        for pk, obj_atual in objetos_atuais.items():
            if pk not in objetos_anteriores:
                record_change(
                    request.user,
                    obj_atual,
                    RegistroAuditoria.Acao.CRIACAO,
                )

    def has_delete_permission(self, request, obj=None):
        return False

    def delete_model(self, request, obj):
        raise PermissionDenied(
            "Clientes não podem ser excluídos; desative o cadastro."
        )

    def delete_queryset(self, request, queryset):
        raise PermissionDenied(
            "Clientes não podem ser excluídos; desative o cadastro."
        )
