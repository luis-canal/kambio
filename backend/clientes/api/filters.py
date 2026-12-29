import django_filters

from clientes.models import (
    Cliente,
    ContatoCliente,
    EnderecoCliente,
    InteracaoCliente,
    PerfilRelacionamento,
)


class ClienteFilter(django_filters.FilterSet):
    tipo_pessoa = django_filters.ChoiceFilter(
        choices=Cliente.TipoPessoa.choices
    )
    ativo = django_filters.BooleanFilter()
    perfis = django_filters.ModelMultipleChoiceFilter(
        field_name="perfis",
        queryset=PerfilRelacionamento.objects.all(),
        distinct=True,
    )
    origem_contato = django_filters.NumberFilter(
        field_name="origem_contato_id"
    )
    responsavel = django_filters.UUIDFilter(
        field_name="responsavel_ultimo_contato_id"
    )
    cadastro_de = django_filters.DateFilter(
        method="filtrar_cadastro_de"
    )
    cadastro_ate = django_filters.DateFilter(
        method="filtrar_cadastro_ate"
    )
    ultimo_contato_de = django_filters.DateFilter(
        method="filtrar_ultimo_contato_de"
    )
    ultimo_contato_ate = django_filters.DateFilter(
        method="filtrar_ultimo_contato_ate"
    )

    class Meta:
        model = Cliente
        fields = ()

    def filtrar_cadastro_de(self, queryset, nome, valor):
        return queryset.filter(criado_em__date__gte=valor)

    def filtrar_cadastro_ate(self, queryset, nome, valor):
        return queryset.filter(criado_em__date__lte=valor)

    def filtrar_ultimo_contato_de(self, queryset, nome, valor):
        return queryset.filter(ultimo_contato_data_hora__date__gte=valor)

    def filtrar_ultimo_contato_ate(self, queryset, nome, valor):
        return queryset.filter(ultimo_contato_data_hora__date__lte=valor)


class ContatoClienteFilter(django_filters.FilterSet):
    cliente = django_filters.NumberFilter(field_name="cliente_id")
    tipo = django_filters.ChoiceFilter(choices=ContatoCliente.Tipo.choices)
    principal = django_filters.BooleanFilter()

    class Meta:
        model = ContatoCliente
        fields = ()


class EnderecoClienteFilter(django_filters.FilterSet):
    cliente = django_filters.NumberFilter(field_name="cliente_id")

    class Meta:
        model = EnderecoCliente
        fields = ()


class InteracaoClienteFilter(django_filters.FilterSet):
    cliente = django_filters.NumberFilter(field_name="cliente_id")
    tipo = django_filters.NumberFilter(field_name="tipo_id")
    responsavel = django_filters.UUIDFilter(field_name="responsavel_id")
    data_de = django_filters.DateFilter(method="filtrar_data_de")
    data_ate = django_filters.DateFilter(method="filtrar_data_ate")
    proximo_contato_de = django_filters.DateFilter(
        method="filtrar_proximo_contato_de"
    )
    proximo_contato_ate = django_filters.DateFilter(
        method="filtrar_proximo_contato_ate"
    )

    class Meta:
        model = InteracaoCliente
        fields = ()

    def filtrar_data_de(self, queryset, nome, valor):
        return queryset.filter(data_hora__date__gte=valor)

    def filtrar_data_ate(self, queryset, nome, valor):
        return queryset.filter(data_hora__date__lte=valor)

    def filtrar_proximo_contato_de(self, queryset, nome, valor):
        return queryset.filter(proximo_contato__date__gte=valor)

    def filtrar_proximo_contato_ate(self, queryset, nome, valor):
        return queryset.filter(proximo_contato__date__lte=valor)
