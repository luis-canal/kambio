from copy import copy

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from estoque.models import Marca, Modelo, Veiculo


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
        fields = "__all__"
        read_only_fields = ("id", "criado_em", "atualizado_em")

    def validate(self, attrs):
        instance = copy(self.instance) if self.instance else Veiculo()
        for field, value in attrs.items():
            setattr(instance, field, value)
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        return attrs
