from copy import copy

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from rest_framework import serializers

from accounts.models import User

from clientes.models import (
    Cliente,
    ContatoCliente,
    EnderecoCliente,
    InteracaoCliente,
    OrigemContato,
    PerfilRelacionamento,
    TipoInteracao,
)


def validar_instancia(instancia, **opcoes):
    try:
        instancia.full_clean(**opcoes)
    except DjangoValidationError as erro:
        raise serializers.ValidationError(
            getattr(erro, "message_dict", erro.messages)
        ) from erro


class PerfilRelacionamentoSerializer(serializers.ModelSerializer):
    class Meta:
        model = PerfilRelacionamento
        fields = ("id", "nome", "descricao", "ativo")
        read_only_fields = ("id",)

    def validate(self, atributos):
        instancia = copy(self.instance) if self.instance else PerfilRelacionamento()
        for campo, valor in atributos.items():
            setattr(instancia, campo, valor)
        validar_instancia(instancia)
        return atributos


class OrigemContatoSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrigemContato
        fields = ("id", "nome", "ativo")
        read_only_fields = ("id",)

    def validate(self, atributos):
        instancia = copy(self.instance) if self.instance else OrigemContato()
        for campo, valor in atributos.items():
            setattr(instancia, campo, valor)
        validar_instancia(instancia)
        return atributos


class TipoInteracaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = TipoInteracao
        fields = ("id", "nome", "ativo")
        read_only_fields = ("id",)

    def validate(self, atributos):
        instancia = copy(self.instance) if self.instance else TipoInteracao()
        for campo, valor in atributos.items():
            setattr(instancia, campo, valor)
        validar_instancia(instancia)
        return atributos


class EnderecoClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = EnderecoCliente
        fields = (
            "id",
            "cliente",
            "cep",
            "rua",
            "numero",
            "complemento",
            "bairro",
            "cidade",
            "estado",
        )
        read_only_fields = ("id",)

    def validate(self, atributos):
        instancia = copy(self.instance) if self.instance else EnderecoCliente()
        for campo, valor in atributos.items():
            setattr(instancia, campo, valor)
        validar_instancia(instancia)
        return atributos


class ContatoClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContatoCliente
        validators = []
        fields = (
            "id",
            "cliente",
            "tipo",
            "valor",
            "descricao",
            "principal",
        )
        read_only_fields = ("id",)

    def validate(self, atributos):
        instancia = copy(self.instance) if self.instance else ContatoCliente()
        for campo, valor in atributos.items():
            setattr(instancia, campo, valor)

        if self.instance and instancia.cliente_id != self.instance.cliente_id:
            raise serializers.ValidationError(
                {"cliente": "Não é possível transferir um contato cadastrado."}
            )

        principal = atributos.get("principal", instancia.principal)
        contatos_do_cliente = ContatoCliente.objects.filter(
            cliente_id=instancia.cliente_id
        )
        if self.instance:
            contatos_do_cliente = contatos_do_cliente.exclude(
                pk=self.instance.pk
            )
        outro_principal = contatos_do_cliente.filter(principal=True).exists()
        if (
            not principal
            and contatos_do_cliente.exists()
            and not outro_principal
        ):
            raise serializers.ValidationError(
                {
                    "principal": (
                        "O cliente precisa manter um contato principal."
                    )
                }
            )

        validar_instancia(instancia, validate_constraints=not principal)
        return atributos


class InteracaoClienteSerializer(serializers.ModelSerializer):
    tipo_nome = serializers.CharField(source="tipo.nome", read_only=True)
    responsavel_nome = serializers.CharField(
        source="responsavel.full_name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = InteracaoCliente
        fields = (
            "id",
            "cliente",
            "tipo",
            "tipo_nome",
            "data_hora",
            "responsavel",
            "responsavel_nome",
            "descricao",
            "proximo_contato",
        )
        read_only_fields = ("id", "tipo_nome", "responsavel_nome")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        tipos = TipoInteracao.objects.filter(ativo=True)
        if self.instance and self.instance.tipo_id:
            tipos = TipoInteracao.objects.filter(
                Q(ativo=True) | Q(pk=self.instance.tipo_id)
            )
        self.fields["tipo"].queryset = tipos

        funcionarios = User.objects.filter(is_active=True)
        if self.instance and self.instance.responsavel_id:
            funcionarios = User.objects.filter(
                Q(is_active=True) | Q(pk=self.instance.responsavel_id)
            )
        self.fields["responsavel"].queryset = funcionarios

    def validate(self, atributos):
        instancia = copy(self.instance) if self.instance else InteracaoCliente()
        for campo, valor in atributos.items():
            setattr(instancia, campo, valor)
        validar_instancia(instancia)
        return atributos


class ClienteEscritaSerializer(serializers.ModelSerializer):
    origem_contato = serializers.PrimaryKeyRelatedField(
        queryset=OrigemContato.objects.none(),
        required=False,
        allow_null=True,
    )
    perfis = serializers.PrimaryKeyRelatedField(
        queryset=PerfilRelacionamento.objects.none(),
        many=True,
        required=False,
    )

    class Meta:
        model = Cliente
        fields = (
            "id",
            "tipo_pessoa",
            "nome",
            "nome_fantasia",
            "documento",
            "data_nascimento",
            "observacoes",
            "origem_contato",
            "perfis",
            "ativo",
            "criado_em",
            "atualizado_em",
        )
        read_only_fields = ("id", "criado_em", "atualizado_em")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        origens = OrigemContato.objects.filter(ativo=True)
        perfis = PerfilRelacionamento.objects.filter(ativo=True)
        if self.instance:
            if self.instance.origem_contato_id:
                origens = OrigemContato.objects.filter(
                    Q(ativo=True) | Q(pk=self.instance.origem_contato_id)
                )
            perfis = PerfilRelacionamento.objects.filter(
                Q(ativo=True)
                | Q(pk__in=self.instance.perfis.values_list("pk", flat=True))
            )
        self.fields["origem_contato"].queryset = origens
        self.fields["perfis"].child_relation.queryset = perfis

    def validate(self, atributos):
        atributos_modelo = {
            campo: valor
            for campo, valor in atributos.items()
            if campo != "perfis"
        }
        instancia = copy(self.instance) if self.instance else Cliente()
        for campo, valor in atributos_modelo.items():
            setattr(instancia, campo, valor)
        validar_instancia(instancia)
        return atributos

    def create(self, dados_validados):
        dados_validados = dict(dados_validados)
        perfis = dados_validados.pop("perfis", [])
        with transaction.atomic():
            cliente = Cliente.objects.create(**dados_validados)
            cliente.perfis.set(perfis)
            return cliente

    def update(self, instancia, dados_validados):
        dados_validados = dict(dados_validados)
        perfis_fornecidos = "perfis" in dados_validados
        perfis = dados_validados.pop("perfis", [])
        with transaction.atomic():
            for campo, valor in dados_validados.items():
                setattr(instancia, campo, valor)
            instancia.save()
            if perfis_fornecidos:
                instancia.perfis.set(perfis)
            return instancia


class ClienteResumoSerializer(serializers.ModelSerializer):
    origem_contato = serializers.PrimaryKeyRelatedField(read_only=True)
    perfis = serializers.PrimaryKeyRelatedField(
        many=True,
        read_only=True,
    )
    ultimo_contato = serializers.DateTimeField(
        source="ultimo_contato_data_hora",
        read_only=True,
        allow_null=True,
    )
    proximo_contato = serializers.DateTimeField(
        source="proximo_contato_data_hora",
        read_only=True,
        allow_null=True,
    )
    responsavel_ultimo_contato_id = serializers.UUIDField(
        read_only=True,
        allow_null=True,
    )
    responsavel_ultimo_contato = serializers.CharField(
        source="responsavel_ultimo_contato_nome",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = Cliente
        fields = (
            "id",
            "tipo_pessoa",
            "nome",
            "nome_fantasia",
            "documento",
            "origem_contato",
            "perfis",
            "ativo",
            "criado_em",
            "ultimo_contato",
            "proximo_contato",
            "responsavel_ultimo_contato_id",
            "responsavel_ultimo_contato",
        )


class ClienteDetalheSerializer(ClienteResumoSerializer):
    endereco = serializers.SerializerMethodField()
    contatos = ContatoClienteSerializer(many=True, read_only=True)
    interacoes = InteracaoClienteSerializer(many=True, read_only=True)

    class Meta(ClienteResumoSerializer.Meta):
        fields = ClienteResumoSerializer.Meta.fields + (
            "data_nascimento",
            "observacoes",
            "atualizado_em",
            "endereco",
            "contatos",
            "interacoes",
        )

    def get_endereco(self, instancia):
        try:
            endereco = instancia.endereco
        except EnderecoCliente.DoesNotExist:
            return None
        return EnderecoClienteSerializer(endereco).data
