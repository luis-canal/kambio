from copy import copy

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from estoque.models import (
    EntradaEstoque,
    Marca,
    Modelo,
    MovimentacaoEstoque,
    Veiculo,
)
from estoque.services import criar_entrada


class MarcaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Marca
        fields = ("id", "nome")


class ModeloSerializer(serializers.ModelSerializer):
    class Meta:
        model = Modelo
        fields = ("id", "marca", "nome")


class VeiculoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Veiculo
        fields = (
            "id",
            "codigo_interno",
            "tipo",
            "placa",
            "modelo",
            "versao",
            "chassi",
            "renavam",
            "ano_fabricacao",
            "ano_modelo",
            "cor",
            "combustivel",
            "cambio",
            "quilometragem",
            "observacoes",
            "criado_em",
            "atualizado_em",
        )
        read_only_fields = (
            "id",
            "codigo_interno",
            "criado_em",
            "atualizado_em",
        )

    def validate(self, attrs):
        attrs = dict(attrs)
        for field in ("placa", "chassi", "renavam"):
            if field in attrs:
                attrs[field] = Veiculo._normalizar_identificador(attrs[field])
        instance = copy(self.instance) if self.instance else Veiculo()
        for field, value in attrs.items():
            setattr(instance, field, value)
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                getattr(exc, "message_dict", exc.messages)
            ) from exc
        return attrs


class EntradaEstoqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = EntradaEstoque
        fields = (
            "id",
            "veiculo",
            "data_entrada",
            "valor_aquisicao",
            "origem",
            "observacoes",
            "situacao",
            "preco_anunciado",
            "encerrada",
            "data_saida",
            "criada_em",
            "atualizada_em",
        )
        read_only_fields = (
            "id",
            "situacao",
            "encerrada",
            "data_saida",
            "criada_em",
            "atualizada_em",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance is not None:
            for field in ("veiculo", "data_entrada", "valor_aquisicao", "origem"):
                self.fields[field].read_only = True

    def validate(self, attrs):
        instance = copy(self.instance) if self.instance else EntradaEstoque()
        for field, value in attrs.items():
            setattr(instance, field, value)
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                getattr(exc, "message_dict", exc.messages)
            ) from exc
        return attrs

    def create(self, validated_data):
        return criar_entrada(
            responsavel=self.context["request"].user,
            **validated_data,
        )


class AlterarSituacaoEntradaSerializer(serializers.Serializer):
    situacao = serializers.ChoiceField(choices=EntradaEstoque.Situacao.choices)
    motivo = serializers.CharField(required=False, allow_blank=True, max_length=255)


class MovimentacaoEstoqueSerializer(serializers.ModelSerializer):
    class Meta:
        model = MovimentacaoEstoque
        fields = (
            "id",
            "entrada",
            "situacao_anterior",
            "situacao_nova",
            "ocorrido_em",
            "responsavel",
            "motivo",
        )
        read_only_fields = fields
