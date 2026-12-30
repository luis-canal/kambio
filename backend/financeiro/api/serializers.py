from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from financeiro.models import (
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
from financeiro.selectors import saldo_conta
from financeiro.services import (
    criar_titulo,
    fechar_periodo,
    registrar_movimentacao,
    reabrir_periodo,
    transferir_contas,
)


class CategoriaFinanceiraSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoriaFinanceira
        fields = ("id", "nome", "natureza", "categoria_pai", "ativa")
        read_only_fields = ("id",)

    def validate(self, attrs):
        instancia = self.instance or CategoriaFinanceira()
        if (
            self.instance
            and "natureza" in attrs
            and attrs["natureza"] != self.instance.natureza
            and self.instance.titulos.exists()
        ):
            raise serializers.ValidationError(
                {"natureza": "Não é possível alterar a natureza de uma categoria já utilizada."}
            )
        for campo, valor in attrs.items():
            setattr(instancia, campo, valor)
        try:
            instancia.full_clean()
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            ) from erro
        return attrs


class ParcelaFinanceiraSerializer(serializers.ModelSerializer):
    valor_pago = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    saldo_aberto = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )
    situacao = serializers.CharField(read_only=True)
    cancelada = serializers.BooleanField(read_only=True)

    class Meta:
        model = ParcelaFinanceira
        fields = (
            "id",
            "numero",
            "valor",
            "data_vencimento",
            "observacoes",
            "valor_pago",
            "saldo_aberto",
            "situacao",
            "cancelada",
        )
        read_only_fields = ("id",)


class ParcelaParaCriarSerializer(serializers.Serializer):
    numero = serializers.IntegerField(min_value=1, required=False)
    valor = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    data_vencimento = serializers.DateField()
    observacoes = serializers.CharField(required=False, allow_blank=True)


class TituloFinanceiroSerializer(serializers.ModelSerializer):
    parcelas = ParcelaFinanceiraSerializer(many=True, read_only=True)
    parcelas_para_criar = ParcelaParaCriarSerializer(
        many=True, write_only=True, required=True
    )
    situacao = serializers.CharField(read_only=True)
    saldo_aberto = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = TituloFinanceiro
        fields = (
            "id",
            "descricao",
            "natureza",
            "categoria",
            "valor",
            "valor_bruto",
            "data_competencia",
            "data_emissao",
            "cliente",
            "veiculo",
            "observacoes",
            "origem_tipo",
            "origem_id",
            "chave_idempotencia",
            "parcelas",
            "parcelas_para_criar",
            "situacao",
            "saldo_aberto",
            "criado_por",
            "criado_em",
            "atualizado_em",
        )
        read_only_fields = (
            "id",
            "criado_por",
            "criado_em",
            "atualizado_em",
        )

    def create(self, validated_data):
        parcelas = validated_data.pop("parcelas_para_criar")
        categoria = validated_data.pop("categoria")
        cliente = validated_data.pop("cliente", None)
        veiculo = validated_data.pop("veiculo", None)
        dados = {
            **validated_data,
            "categoria_id": categoria.pk,
            "cliente_id": cliente.pk if cliente else None,
            "veiculo_id": veiculo.pk if veiculo else None,
        }
        return criar_titulo(
            dados=dados,
            parcelas=parcelas,
            responsavel=self.context["request"].user,
        )

    def update(self, instance, validated_data):
        raise serializers.ValidationError(
            "Títulos não podem ser editados após o registro; cancele o título e crie outro."
        )


class ContaFinanceiraSerializer(serializers.ModelSerializer):
    saldo_atual = serializers.SerializerMethodField()

    class Meta:
        model = ContaFinanceira
        fields = (
            "id",
            "nome",
            "tipo",
            "saldo_inicial",
            "data_saldo_inicial",
            "saldo_atual",
            "ativa",
            "criada_em",
        )
        read_only_fields = ("id", "saldo_atual", "criada_em")

    def get_saldo_atual(self, obj):
        return saldo_conta(obj)

    def validate(self, attrs):
        if self.instance and self.instance.movimentacoes.exists():
            for campo in ("saldo_inicial", "data_saldo_inicial"):
                if campo in attrs and attrs[campo] != getattr(self.instance, campo):
                    raise serializers.ValidationError(
                        {campo: "O saldo inicial não pode ser alterado após movimentações."}
                    )
        instancia = self.instance or ContaFinanceira()
        for campo, valor in attrs.items():
            setattr(instancia, campo, valor)
        try:
            instancia.full_clean()
        except DjangoValidationError as erro:
            raise serializers.ValidationError(
                getattr(erro, "message_dict", erro.messages)
            ) from erro
        return attrs


class AlocacaoEntradaSerializer(serializers.Serializer):
    parcela_id = serializers.IntegerField(min_value=1)
    valor = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )


class RegistrarMovimentacaoSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=MovimentacaoCaixa.Tipo.choices)
    valor = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    data = serializers.DateField()
    conta = serializers.PrimaryKeyRelatedField(queryset=ContaFinanceira.objects.all())
    forma_pagamento = serializers.ChoiceField(
        choices=MovimentacaoCaixa.FormaPagamento.choices
    )
    alocacoes = AlocacaoEntradaSerializer(many=True)
    observacoes = serializers.CharField(required=False, allow_blank=True)
    chave_idempotencia = serializers.CharField(
        max_length=100, required=False, allow_blank=False
    )

    def create(self, validated_data):
        conta = validated_data.pop("conta")
        return registrar_movimentacao(
            **validated_data,
            conta_id=conta.pk,
            responsavel=self.context["request"].user,
        )


class AlocacaoMovimentacaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = AlocacaoMovimentacao
        fields = ("id", "parcela", "valor")
        read_only_fields = fields


class MovimentacaoCaixaSerializer(serializers.ModelSerializer):
    alocacoes = AlocacaoMovimentacaoSerializer(many=True, read_only=True)

    class Meta:
        model = MovimentacaoCaixa
        fields = (
            "id",
            "tipo",
            "valor",
            "data",
            "conta",
            "forma_pagamento",
            "responsavel",
            "observacoes",
            "transferencia",
            "alocacoes",
            "criada_em",
        )
        read_only_fields = fields


class TransferenciaContaSerializer(serializers.ModelSerializer):
    class Meta:
        model = TransferenciaConta
        fields = (
            "id",
            "conta_origem",
            "conta_destino",
            "valor",
            "data",
            "forma_pagamento",
            "observacoes",
            "responsavel",
            "criada_em",
        )
        read_only_fields = ("id", "responsavel", "criada_em")

    def create(self, validated_data):
        origem = validated_data.pop("conta_origem")
        destino = validated_data.pop("conta_destino")
        return transferir_contas(
            **validated_data,
            conta_origem_id=origem.pk,
            conta_destino_id=destino.pk,
            responsavel=self.context["request"].user,
        )


class FechamentoFinanceiroSerializer(serializers.ModelSerializer):
    fechado = serializers.BooleanField(read_only=True)

    class Meta:
        model = FechamentoFinanceiro
        fields = (
            "id",
            "ano",
            "mes",
            "fechado",
            "fechado_em",
            "fechado_por",
            "reaberto_em",
            "reaberto_por",
            "observacoes",
        )
        read_only_fields = (
            "id",
            "fechado",
            "fechado_em",
            "fechado_por",
            "reaberto_em",
            "reaberto_por",
        )

    def create(self, validated_data):
        return fechar_periodo(
            **validated_data,
            responsavel=self.context["request"].user,
        )

    def update(self, instance, validated_data):
        raise serializers.ValidationError(
            "Use a ação específica de reabertura para alterar um período fechado."
        )


class ReabrirPeriodoSerializer(serializers.Serializer):
    observacoes = serializers.CharField(required=False, allow_blank=True)

    def save(self, **kwargs):
        return reabrir_periodo(
            self.context["fechamento_id"],
            responsavel=self.context["request"].user,
            **self.validated_data,
        )


class AnexoFinanceiroSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnexoFinanceiro
        fields = (
            "id",
            "titulo",
            "movimentacao",
            "arquivo",
            "nome",
            "enviado_por",
            "enviado_em",
        )
        read_only_fields = ("id", "enviado_por", "enviado_em")

    def create(self, validated_data):
        return AnexoFinanceiro.objects.create(
            **validated_data,
            enviado_por=self.context["request"].user,
        )

    def validate(self, attrs):
        if not attrs.get("titulo") and not attrs.get("movimentacao"):
            raise serializers.ValidationError(
                "Associe o anexo a um título ou a uma movimentação."
            )
        return attrs


class FiltroFluxoCaixaSerializer(serializers.Serializer):
    data_inicio = serializers.DateField()
    data_fim = serializers.DateField()
    categoria = serializers.IntegerField(min_value=1, required=False)
    tipo = serializers.ChoiceField(
        choices=MovimentacaoCaixa.Tipo.choices,
        required=False,
    )

    def validate(self, attrs):
        if attrs["data_inicio"] > attrs["data_fim"]:
            raise serializers.ValidationError(
                {"data_fim": "A data final deve ser igual ou posterior à inicial."}
            )
        return attrs


class FiltroFluxoFuturoSerializer(serializers.Serializer):
    data_inicio = serializers.DateField(required=False)
    data_fim = serializers.DateField(required=False)
    natureza = serializers.ChoiceField(
        choices=TituloFinanceiro.Natureza.choices,
        required=False,
    )

    def validate(self, attrs):
        if (
            attrs.get("data_inicio")
            and attrs.get("data_fim")
            and attrs["data_inicio"] > attrs["data_fim"]
        ):
            raise serializers.ValidationError(
                {"data_fim": "A data final deve ser igual ou posterior à inicial."}
            )
        return attrs
