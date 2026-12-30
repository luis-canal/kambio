from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from clientes.models import Cliente
from estoque.models import Veiculo


class ExclusaoFinanceiraBloqueadaQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError(
            "Registros financeiros não podem ser excluídos; use uma operação de cancelamento."
        )


class RegistroFinanceiroIndeletavel(models.Model):
    objects = ExclusaoFinanceiraBloqueadaQuerySet.as_manager()

    class Meta:
        abstract = True

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Registros financeiros não podem ser excluídos; use uma operação de cancelamento."
        )


class CategoriaFinanceira(RegistroFinanceiroIndeletavel):
    class Natureza(models.TextChoices):
        DESPESA = "despesa", "Despesa"
        RECEITA = "receita", "Receita"

    nome = models.CharField(max_length=100)
    natureza = models.CharField(max_length=10, choices=Natureza.choices)
    categoria_pai = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="subcategorias",
        null=True,
        blank=True,
    )
    ativa = models.BooleanField(default=True)

    class Meta:
        ordering = ("natureza", "categoria_pai__nome", "nome")
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower("nome"),
                "natureza",
                condition=Q(categoria_pai__isnull=True),
                name="fin_categoria_raiz_unica",
            ),
            models.UniqueConstraint(
                models.functions.Lower("nome"),
                "natureza",
                "categoria_pai",
                condition=Q(categoria_pai__isnull=False),
                name="fin_subcategoria_nome_unico",
            ),
        ]
        verbose_name = "categoria financeira"
        verbose_name_plural = "categorias financeiras"

    def clean(self):
        super().clean()
        if self.categoria_pai_id:
            if self.categoria_pai_id == self.pk:
                raise ValidationError(
                    {"categoria_pai": "Uma categoria não pode ser sua própria subcategoria."}
                )
            pai = self.categoria_pai
            if pai.natureza != self.natureza:
                raise ValidationError(
                    {"categoria_pai": "A categoria e a subcategoria devem ter a mesma natureza."}
                )
            if pai.categoria_pai_id:
                raise ValidationError(
                    {"categoria_pai": "A hierarquia permite somente categoria e subcategoria."}
                )

    def __str__(self):
        if self.categoria_pai_id:
            return f"{self.categoria_pai.nome} / {self.nome}"
        return self.nome


class TituloFinanceiro(RegistroFinanceiroIndeletavel):
    class Natureza(models.TextChoices):
        A_PAGAR = "a_pagar", "A pagar"
        A_RECEBER = "a_receber", "A receber"

    descricao = models.CharField(max_length=200)
    natureza = models.CharField(max_length=10, choices=Natureza.choices)
    categoria = models.ForeignKey(
        CategoriaFinanceira,
        on_delete=models.PROTECT,
        related_name="titulos",
    )
    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    valor_bruto = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    data_competencia = models.DateField()
    data_emissao = models.DateField(default=timezone.localdate)
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT,
        related_name="titulos_financeiros",
        null=True,
        blank=True,
    )
    veiculo = models.ForeignKey(
        Veiculo,
        on_delete=models.PROTECT,
        related_name="titulos_financeiros",
        null=True,
        blank=True,
    )
    observacoes = models.TextField(blank=True)
    origem_tipo = models.CharField(max_length=80, blank=True)
    origem_id = models.CharField(max_length=100, blank=True)
    chave_idempotencia = models.CharField(
        max_length=100, unique=True, null=True, blank=True
    )
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="titulos_financeiros_criados",
        null=True,
        blank=True,
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-data_competencia", "-pk")
        permissions = [
            (
                "view_analise_financeira",
                "Pode consultar relatórios e indicadores financeiros",
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(valor__gt=0),
                name="fin_titulo_valor_positivo",
            ),
            models.CheckConstraint(
                condition=Q(valor_bruto__isnull=True)
                | Q(valor_bruto__gte=F("valor")),
                name="fin_titulo_bruto_gte_liquido",
            ),
            models.CheckConstraint(
                condition=(
                    Q(chave_idempotencia__isnull=True)
                    | ~Q(chave_idempotencia="")
                ),
                name="fin_chave_idempotencia_nao_vazia",
            ),
        ]
        verbose_name = "título financeiro"
        verbose_name_plural = "títulos financeiros"

    def clean(self):
        super().clean()
        if self.valor_bruto is not None and self.valor_bruto < self.valor:
            raise ValidationError(
                {"valor_bruto": "O valor bruto não pode ser menor que o valor líquido."}
            )
        if not self.categoria_id:
            return
        natureza_esperada = (
            CategoriaFinanceira.Natureza.DESPESA
            if self.natureza == self.Natureza.A_PAGAR
            else CategoriaFinanceira.Natureza.RECEITA
        )
        if self.categoria.natureza != natureza_esperada:
            raise ValidationError(
                {"categoria": "A natureza da categoria não corresponde ao título."}
            )

    @property
    def situacao(self):
        parcelas = list(self.parcelas.all())
        ativas = [parcela for parcela in parcelas if not parcela.cancelada]
        if parcelas and not ativas:
            return ParcelaFinanceira.Situacao.CANCELADA
        saldo = sum((parcela.saldo_aberto for parcela in ativas), Decimal("0.00"))
        if saldo <= 0:
            return ParcelaFinanceira.Situacao.LIQUIDADA
        pago = sum((parcela.valor_pago for parcela in ativas), Decimal("0.00"))
        if any(parcela.data_vencimento < timezone.localdate() for parcela in ativas):
            return ParcelaFinanceira.Situacao.VENCIDA
        if pago > 0:
            return ParcelaFinanceira.Situacao.PARCIAL
        return ParcelaFinanceira.Situacao.ABERTA

    @property
    def saldo_aberto(self):
        return sum(
            (
                parcela.saldo_aberto
                for parcela in self.parcelas.all()
                if not parcela.cancelada
            ),
            Decimal("0.00"),
        )

    def __str__(self):
        return self.descricao


class ParcelaFinanceira(RegistroFinanceiroIndeletavel):
    class Situacao(models.TextChoices):
        ABERTA = "aberta", "Em aberto"
        PARCIAL = "parcial", "Parcialmente paga/recebida"
        LIQUIDADA = "liquidada", "Paga/recebida"
        VENCIDA = "vencida", "Vencida"
        CANCELADA = "cancelada", "Cancelada"

    titulo = models.ForeignKey(
        TituloFinanceiro,
        on_delete=models.PROTECT,
        related_name="parcelas",
    )
    numero = models.PositiveSmallIntegerField()
    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    data_vencimento = models.DateField()
    observacoes = models.TextField(blank=True)
    cancelada_em = models.DateTimeField(null=True, blank=True)
    cancelada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="parcelas_financeiras_canceladas",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("titulo_id", "numero")
        constraints = [
            models.UniqueConstraint(
                fields=("titulo", "numero"),
                name="fin_parcela_numero_unico",
            ),
            models.CheckConstraint(
                condition=Q(numero__gt=0),
                name="fin_parcela_numero_positivo",
            ),
            models.CheckConstraint(
                condition=Q(valor__gt=0),
                name="fin_parcela_valor_positivo",
            ),
        ]
        verbose_name = "parcela financeira"
        verbose_name_plural = "parcelas financeiras"

    @property
    def cancelada(self):
        return self.cancelada_em is not None

    @property
    def valor_pago(self):
        alocacoes_prefetch = getattr(
            self, "_prefetched_objects_cache", {}
        ).get("alocacoes")
        if alocacoes_prefetch is not None:
            return sum(
                (alocacao.valor for alocacao in alocacoes_prefetch),
                Decimal("0.00"),
            )
        return self.alocacoes.aggregate(total=models.Sum("valor"))["total"] or Decimal("0.00")

    @property
    def saldo_aberto(self):
        if self.cancelada:
            return Decimal("0.00")
        return self.valor - self.valor_pago

    @property
    def situacao(self):
        if self.cancelada:
            return self.Situacao.CANCELADA
        pago = self.valor_pago
        if pago >= self.valor:
            return self.Situacao.LIQUIDADA
        if self.data_vencimento < timezone.localdate():
            return self.Situacao.VENCIDA
        if pago > 0:
            return self.Situacao.PARCIAL
        return self.Situacao.ABERTA

    def __str__(self):
        return f"{self.titulo} — parcela {self.numero}"


class ContaFinanceira(RegistroFinanceiroIndeletavel):
    class Tipo(models.TextChoices):
        CAIXA = "caixa", "Caixa físico"
        BANCARIA = "bancaria", "Conta bancária"
        OUTRA = "outra", "Outra conta"

    nome = models.CharField(max_length=100)
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    saldo_inicial = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    data_saldo_inicial = models.DateField(default=timezone.localdate)
    ativa = models.BooleanField(default=True)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("nome",)
        constraints = [
            models.CheckConstraint(
                condition=Q(saldo_inicial__gte=0),
                name="fin_saldo_inicial_nao_negativo",
            )
        ]
        verbose_name = "conta financeira"
        verbose_name_plural = "contas financeiras"

    def clean(self):
        super().clean()
        if self.data_saldo_inicial > timezone.localdate():
            raise ValidationError(
                {"data_saldo_inicial": "A data do saldo inicial não pode estar no futuro."}
            )

    def __str__(self):
        return self.nome


class TransferenciaConta(RegistroFinanceiroIndeletavel):
    conta_origem = models.ForeignKey(
        ContaFinanceira,
        on_delete=models.PROTECT,
        related_name="transferencias_enviadas",
    )
    conta_destino = models.ForeignKey(
        ContaFinanceira,
        on_delete=models.PROTECT,
        related_name="transferencias_recebidas",
    )
    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    data = models.DateField()
    forma_pagamento = models.CharField(max_length=20, blank=True)
    observacoes = models.TextField(blank=True)
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="transferencias_financeiras",
        null=True,
        blank=True,
    )
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-data", "-pk")
        constraints = [
            models.CheckConstraint(condition=Q(valor__gt=0), name="fin_transferencia_valor_positivo"),
            models.CheckConstraint(
                condition=~Q(conta_origem=models.F("conta_destino")),
                name="fin_transferencia_contas_distintas",
            ),
        ]
        verbose_name = "transferência entre contas"
        verbose_name_plural = "transferências entre contas"

    def clean(self):
        super().clean()
        if self.conta_origem_id == self.conta_destino_id:
            raise ValidationError("As contas de origem e destino devem ser diferentes.")

    def __str__(self):
        return f"{self.conta_origem} → {self.conta_destino} ({self.valor})"


class MovimentacaoCaixa(RegistroFinanceiroIndeletavel):
    class Tipo(models.TextChoices):
        ENTRADA = "entrada", "Entrada"
        SAIDA = "saida", "Saída"

    class FormaPagamento(models.TextChoices):
        PIX = "pix", "PIX"
        DINHEIRO = "dinheiro", "Dinheiro"
        TRANSFERENCIA = "transferencia", "Transferência"
        CARTAO = "cartao", "Cartão"
        BOLETO = "boleto", "Boleto"
        CHEQUE = "cheque", "Cheque"
        OUTRA = "outra", "Outra"

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    data = models.DateField()
    conta = models.ForeignKey(
        ContaFinanceira,
        on_delete=models.PROTECT,
        related_name="movimentacoes",
    )
    forma_pagamento = models.CharField(
        max_length=20, choices=FormaPagamento.choices
    )
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="movimentacoes_caixa",
        null=True,
        blank=True,
    )
    observacoes = models.TextField(blank=True)
    transferencia = models.ForeignKey(
        TransferenciaConta,
        on_delete=models.PROTECT,
        related_name="movimentacoes",
        null=True,
        blank=True,
    )
    chave_idempotencia = models.CharField(
        max_length=100, unique=True, null=True, blank=True
    )
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-data", "-pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(valor__gt=0),
                name="fin_movimentacao_valor_positivo",
            )
        ]
        verbose_name = "movimentação de caixa"
        verbose_name_plural = "movimentações de caixa"

    def __str__(self):
        return f"{self.get_tipo_display()} — {self.valor} — {self.data:%d/%m/%Y}"


class AlocacaoMovimentacao(RegistroFinanceiroIndeletavel):
    movimentacao = models.ForeignKey(
        MovimentacaoCaixa,
        on_delete=models.PROTECT,
        related_name="alocacoes",
    )
    parcela = models.ForeignKey(
        ParcelaFinanceira,
        on_delete=models.PROTECT,
        related_name="alocacoes",
    )
    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("movimentacao", "parcela"),
                name="fin_alocacao_mov_parcela_unica",
            ),
            models.CheckConstraint(
                condition=Q(valor__gt=0),
                name="fin_alocacao_valor_positivo",
            ),
        ]
        verbose_name = "alocação de movimentação"
        verbose_name_plural = "alocações de movimentações"

    def clean(self):
        super().clean()
        if not self.movimentacao_id or not self.parcela_id:
            return
        natureza = self.parcela.titulo.natureza
        tipo_esperado = (
            MovimentacaoCaixa.Tipo.SAIDA
            if natureza == TituloFinanceiro.Natureza.A_PAGAR
            else MovimentacaoCaixa.Tipo.ENTRADA
        )
        if self.movimentacao.tipo != tipo_esperado:
            raise ValidationError(
                {"movimentacao": "O tipo da movimentação não corresponde à natureza da parcela."}
            )


class AnexoFinanceiro(RegistroFinanceiroIndeletavel):
    titulo = models.ForeignKey(
        TituloFinanceiro,
        on_delete=models.PROTECT,
        related_name="anexos",
        null=True,
        blank=True,
    )
    movimentacao = models.ForeignKey(
        MovimentacaoCaixa,
        on_delete=models.PROTECT,
        related_name="anexos",
        null=True,
        blank=True,
    )
    arquivo = models.FileField(upload_to="financeiro/%Y/%m/")
    nome = models.CharField(max_length=255)
    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="anexos_financeiros",
        null=True,
        blank=True,
    )
    enviado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(titulo__isnull=False)
                | Q(movimentacao__isnull=False),
                name="fin_anexo_com_referencia",
            )
        ]
        verbose_name = "anexo financeiro"
        verbose_name_plural = "anexos financeiros"

    def clean(self):
        super().clean()
        if not self.titulo_id and not self.movimentacao_id:
            raise ValidationError("O anexo deve estar associado a um título ou movimentação.")

    def __str__(self):
        return self.nome


class FechamentoFinanceiro(RegistroFinanceiroIndeletavel):
    ano = models.PositiveSmallIntegerField()
    mes = models.PositiveSmallIntegerField()
    fechado_em = models.DateTimeField(null=True, blank=True)
    fechado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="fechamentos_financeiros",
        null=True,
        blank=True,
    )
    reaberto_em = models.DateTimeField(null=True, blank=True)
    reaberto_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reaberturas_financeiras",
        null=True,
        blank=True,
    )
    observacoes = models.TextField(blank=True)

    class Meta:
        ordering = ("-ano", "-mes")
        constraints = [
            models.UniqueConstraint(
                fields=("ano", "mes"),
                name="fin_fechamento_mes_unico",
            ),
            models.CheckConstraint(
                condition=Q(mes__gte=1, mes__lte=12),
                name="fin_fechamento_mes_valido",
            ),
            models.CheckConstraint(
                condition=Q(ano__gte=2000),
                name="fin_fechamento_ano_valido",
            ),
        ]
        verbose_name = "fechamento financeiro"
        verbose_name_plural = "fechamentos financeiros"

    @property
    def fechado(self):
        return self.fechado_em is not None and self.reaberto_em is None

    def __str__(self):
        return f"{self.mes:02d}/{self.ano}"
