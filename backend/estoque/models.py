import re
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q
from django.db.models.functions import Lower
from django.utils import timezone


class Marca(models.Model):
    nome = models.CharField(max_length=50)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        constraints = [
            models.UniqueConstraint(
                Lower("nome"),
                name="marca_nome_unico",
                violation_error_message="Esta marca já está cadastrada.",
            )
        ]

    def __str__(self):
        return self.nome


class Modelo(models.Model):
    marca = models.ForeignKey(
        Marca, on_delete=models.PROTECT, related_name="modelos"
    )
    nome = models.CharField(max_length=80)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["marca__nome", "nome"]
        constraints = [
            models.UniqueConstraint(
                "marca",
                Lower("nome"),
                name="modelo_unico_por_marca",
                violation_error_message="Este modelo já está cadastrado nesta marca.",
            )
        ]

    def __str__(self):
        return f"{self.marca} {self.nome}"


class Veiculo(models.Model):
    class Tipo(models.TextChoices):
        AUTOMOVEL = "automovel", "Automóvel"
        MOTOCICLETA = "motocicleta", "Motocicleta"
        CAMINHAO = "caminhao", "Caminhão"
        UTILITARIO = "utilitario", "Utilitário"
        OUTRO = "outro", "Outro"

    class Cor(models.TextChoices):
        AMARELA = "amarela", "Amarela"
        AZUL = "azul", "Azul"
        BEGE = "bege", "Bege"
        BRANCA = "branca", "Branca"
        CINZA = "cinza", "Cinza"
        DOURADA = "dourada", "Dourada"
        GRENA = "grena", "Grená"
        LARANJA = "laranja", "Laranja"
        MARROM = "marrom", "Marrom"
        PRATA = "prata", "Prata"
        PRETA = "preta", "Preta"
        ROSA = "rosa", "Rosa"
        ROXA = "roxa", "Roxa"
        VERDE = "verde", "Verde"
        VERMELHA = "vermelha", "Vermelha"
        FANTASIA = "fantasia", "Fantasia"

    class Combustivel(models.TextChoices):
        GASOLINA = "gasolina", "Gasolina"
        DIESEL = "diesel", "Diesel"
        ELETRICO = "eletrico", "Elétrico"
        HIBRIDO = "hibrido", "Híbrido"
        FLEX = "flex", "Flex"
        ETANOL = "etanol", "Etanol"

    class Cambio(models.TextChoices):
        MANUAL = "manual", "Manual"
        AUTOMATICO = "automatico", "Automático"

    codigo_interno = models.UUIDField(
        default=uuid.uuid4, unique=True, editable=False
    )
    tipo = models.CharField(
        "tipo de veículo",
        max_length=20,
        choices=Tipo.choices,
        default=Tipo.AUTOMOVEL,
    )
    placa = models.CharField(max_length=10, null=True, blank=True)
    modelo = models.ForeignKey(
        Modelo, on_delete=models.PROTECT, related_name="veiculos"
    )
    versao = models.CharField("versão", max_length=100, blank=True)
    chassi = models.CharField(max_length=30, null=True, blank=True)
    renavam = models.CharField(
        "RENAVAM", max_length=11, null=True, blank=True
    )
    ano_fabricacao = models.PositiveSmallIntegerField(
        "ano de fabricação",
        validators=[MinValueValidator(1900)],
        null=True,
        blank=True,
    )
    ano_modelo = models.PositiveSmallIntegerField(
        "ano do modelo",
        validators=[MinValueValidator(1900)],
        null=True,
        blank=True,
    )
    cor = models.CharField("cor", max_length=20, choices=Cor.choices, blank=True)
    combustivel = models.CharField(
        "combustível", max_length=20, choices=Combustivel.choices, blank=True
    )
    cambio = models.CharField(
        "câmbio", max_length=20, choices=Cambio.choices, blank=True
    )
    quilometragem = models.PositiveIntegerField(null=True, blank=True)
    observacoes = models.TextField("observações", blank=True)

    criado_em = models.DateTimeField("criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "veículo"
        verbose_name_plural = "veículos"
        ordering = ["-criado_em"]
        permissions = [
            ("delete_vehicle_photo", "Can delete vehicle photos"),
            ("view_inventory_analytics", "Can view inventory analytics"),
            (
                "delete_vehicle_without_operations",
                "Can delete vehicles without stock operations",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                Lower("placa"),
                condition=Q(placa__isnull=False) & ~Q(placa=""),
                name="veiculo_placa_preenchida_unica",
            ),
            models.UniqueConstraint(
                Lower("chassi"),
                condition=Q(chassi__isnull=False) & ~Q(chassi=""),
                name="veiculo_chassi_preenchido_unico",
            ),
            models.UniqueConstraint(
                Lower("renavam"),
                condition=Q(renavam__isnull=False) & ~Q(renavam=""),
                name="veiculo_renavam_preenchido_unico",
            ),
            models.CheckConstraint(
                condition=(
                    Q(ano_fabricacao__isnull=True)
                    | Q(ano_modelo__isnull=True)
                    | Q(ano_modelo__gte=F("ano_fabricacao"))
                ),
                name="ano_modelo_nao_anterior_fabricacao",
            ),
        ]

    def __str__(self):
        identificador = self.placa or str(self.codigo_interno)
        return f"{self.modelo} - {identificador}"

    @staticmethod
    def _normalizar_identificador(valor):
        if not valor:
            return None
        normalizado = "".join(valor.split()).upper()
        return normalizado or None

    def normalizar_identificadores(self):
        self.placa = self._normalizar_identificador(self.placa)
        self.chassi = self._normalizar_identificador(self.chassi)
        self.renavam = self._normalizar_identificador(self.renavam)

    def clean_fields(self, exclude=None):
        self.normalizar_identificadores()
        return super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        self.normalizar_identificadores()
        erros = {}

        if self.placa and not re.fullmatch(
            r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", self.placa
        ):
            erros["placa"] = "Informe uma placa brasileira válida."

        if self.chassi:
            if not re.fullmatch(r"[A-Z0-9-]{1,30}", self.chassi):
                erros["chassi"] = "Use somente letras, números e hífen."
            elif len(self.chassi) == 17 and not re.fullmatch(
                r"[A-HJ-NPR-Z0-9]{17}", self.chassi
            ):
                erros["chassi"] = (
                    "Um chassi VIN de 17 caracteres não pode conter I, O ou Q."
                )

        if self.renavam and not re.fullmatch(r"[0-9]{11}", self.renavam):
            erros["renavam"] = "O RENAVAM deve ter 11 dígitos."

        for campo, rotulo in (
            ("placa", "Esta placa"),
            ("chassi", "Este chassi"),
            ("renavam", "Este RENAVAM"),
        ):
            valor = getattr(self, campo)
            if not valor:
                continue
            existentes = Veiculo.objects.filter(
                **{f"{campo}__iexact": valor}
            )
            if self.pk:
                existentes = existentes.exclude(pk=self.pk)
            if existentes.exists():
                erros[campo] = f"{rotulo} já está cadastrado."

        if self.pk:
            quilometragem_anterior = (
                Veiculo.objects.filter(pk=self.pk)
                .values_list("quilometragem", flat=True)
                .first()
            )
            if quilometragem_anterior is not None and (
                self.quilometragem is None
                or self.quilometragem < quilometragem_anterior
            ):
                erros["quilometragem"] = (
                    "A quilometragem não pode ser menor que a medição anterior."
                )

        ano_atual = timezone.localdate().year
        for campo in ("ano_fabricacao", "ano_modelo"):
            ano = getattr(self, campo)
            if ano is not None and ano > ano_atual:
                erros[campo] = "O ano não pode estar no futuro."

        if (
            self.ano_fabricacao is not None
            and self.ano_modelo is not None
            and self.ano_modelo < self.ano_fabricacao
        ):
            erros["ano_modelo"] = (
                "O ano do modelo não pode ser anterior ao ano de fabricação."
            )

        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        self.normalizar_identificadores()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "quilometragem" not in update_fields:
            return super().save(*args, **kwargs)

        with transaction.atomic():
            quilometragem_anterior = None
            if self.pk:
                quilometragem_anterior = (
                    type(self)
                    .objects.select_for_update()
                    .filter(pk=self.pk)
                    .values_list("quilometragem", flat=True)
                    .first()
                )
            if quilometragem_anterior is not None and (
                self.quilometragem is None
                or self.quilometragem < quilometragem_anterior
            ):
                raise ValidationError(
                    {
                        "quilometragem": (
                            "A quilometragem não pode ser reduzida ou removida."
                        )
                    }
                )

            resultado = super().save(*args, **kwargs)
            if (
                self.quilometragem is not None
                and self.quilometragem != quilometragem_anterior
            ):
                HistoricoQuilometragem.objects.create(
                    veiculo=self,
                    quilometragem=self.quilometragem,
                    motivo=(
                        "Medição inicial do cadastro."
                        if quilometragem_anterior is None
                        else "Atualização de quilometragem."
                    ),
                )
            return resultado


class EntradaEstoque(models.Model):
    class Situacao(models.TextChoices):
        EM_PREPARACAO = "em_preparacao", "Em preparação"
        DISPONIVEL = "disponivel", "Disponível"
        RESERVADO = "reservado", "Reservado"
        VENDIDO = "vendido", "Vendido"
        RETIRADO = "retirado", "Retirado"

    class Origem(models.TextChoices):
        COMPRA = "compra", "Compra"
        CONSIGNACAO = "consignacao", "Consignação"
        TROCA = "troca", "Troca"
        DEVOLUCAO = "devolucao", "Devolução"
        OUTRA = "outra", "Outra"

    veiculo = models.ForeignKey(
        Veiculo, on_delete=models.PROTECT, related_name="entradas_estoque"
    )
    data_entrada = models.DateField("data de entrada")
    valor_aquisicao = models.DecimalField(
        "valor de aquisição",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    origem = models.CharField(
        max_length=20, choices=Origem.choices, default=Origem.COMPRA
    )
    observacoes = models.TextField(blank=True)
    situacao = models.CharField(
        "situação",
        max_length=15,
        choices=Situacao.choices,
        default=Situacao.EM_PREPARACAO,
    )
    preco_anunciado = models.DecimalField(
        "preço anunciado",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    encerrada = models.BooleanField(default=False)
    data_saida = models.DateField("data de saída", null=True, blank=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-data_entrada", "-pk")
        permissions = [
            ("change_stock_entry_status", "Can change stock entry status"),
            ("change_stock_entry_price", "Can change stock entry advertised price"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("veiculo",),
                condition=Q(encerrada=False),
                name="uma_entrada_aberta_por_veiculo",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        encerrada=False,
                        situacao__in=(
                            "em_preparacao",
                            "disponivel",
                            "reservado",
                        ),
                        data_saida__isnull=True,
                    )
                    | Q(
                        encerrada=True,
                        situacao__in=(
                            "vendido",
                            "retirado",
                        ),
                    )
                ),
                name="situacao_coerente_com_encerramento",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(valor_aquisicao__isnull=True)
                        | Q(valor_aquisicao__gt=0)
                    )
                    & (
                        Q(preco_anunciado__isnull=True)
                        | Q(preco_anunciado__gt=0)
                    )
                ),
                name="valores_entrada_positivos",
            ),
        ]

    def clean(self):
        super().clean()
        situacao_final = self.situacao in (
            self.Situacao.VENDIDO,
            self.Situacao.RETIRADO,
        )
        erros = {}
        if situacao_final != self.encerrada:
            erros["encerrada"] = (
                "Somente situações vendida ou retirada encerram uma entrada."
            )
        if not self.encerrada and self.data_saida is not None:
            erros["data_saida"] = (
                "Uma entrada aberta não pode ter data de saída."
            )
        if erros:
            raise ValidationError(erros)

    def __str__(self):
        return f"{self.veiculo} — {self.get_situacao_display()}"


class HistoricoQuilometragem(models.Model):
    veiculo = models.ForeignKey(
        Veiculo,
        on_delete=models.CASCADE,
        related_name="historico_quilometragem",
    )
    quilometragem = models.PositiveIntegerField()
    registrado_em = models.DateTimeField(
        default=timezone.now, editable=False
    )
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="medicoes_quilometragem",
    )
    motivo = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("-registrado_em", "-pk")

    def __str__(self):
        return f"{self.veiculo}: {self.quilometragem} km"


class MovimentacaoEstoque(models.Model):
    entrada = models.ForeignKey(
        EntradaEstoque,
        on_delete=models.PROTECT,
        related_name="movimentacoes",
    )
    situacao_anterior = models.CharField(
        max_length=15, choices=EntradaEstoque.Situacao.choices, blank=True
    )
    situacao_nova = models.CharField(
        max_length=15, choices=EntradaEstoque.Situacao.choices
    )
    ocorrido_em = models.DateTimeField(auto_now_add=True)
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimentacoes_estoque",
    )
    motivo = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("-ocorrido_em", "-pk")

    def __str__(self):
        return (
            f"{self.entrada}: {self.situacao_anterior or '—'}"
            f" → {self.situacao_nova}"
        )
