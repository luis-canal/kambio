from django.db import models
from django.core.validators import MinValueValidator, RegexValidator
from django.core.exceptions import ValidationError
from django.db import models
from decimal import Decimal
from django.db.models.functions import Lower

class Marca(models.Model):
    nome = models.CharField(max_length=50)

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
    class Situacao(models.TextChoices):
        EM_PREPARACAO = "em_preparacao", "Em Preparação"
        DISPONIVEL = "disponivel", "Disponível"
        RESERVADO = "reservado", "Reservado"
        VENDIDO = "vendido", "Vendido"
        RETIRADO = "retirado", "Retirado"
    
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
    
    placa = models.CharField(
        max_length=7,
        unique=True,
        validators=[
            RegexValidator(
                r"^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$",
                "Informe uma placa válida, como ABC1234 ou ABC1D23.",
            )
        ],
        help_text="Letras maiúsculas, sem hífen."
    )

    modelo = models.ForeignKey(
        Modelo, on_delete=models.PROTECT, related_name='veiculos'
    )
    versao = models.CharField("versão", max_length=100, blank=True)
    chassi = models.CharField(
        max_length=17,
        unique=True,
        validators=[
            RegexValidator(
                r"^[A-HJ-NPR-Z0-9]{17}$",
                "O chassi deve ter 17 caracteres, sem as letras I, O e Q.",
            )
        ]
    )
    renavam = models.CharField(
        "RENAVAM",
        max_length=11,
        unique=True,
        validators=[
            RegexValidator(r"^[0-9]{11}$", "O RENAVAM deve ter 11 dígitos.")
        ],
        help_text="Complete com zeros à esquerda, se necessário.",
    )
    ano_fabricacao = models.PositiveSmallIntegerField(
        "ano de fabricação", validators=[MinValueValidator(1900)]
    )
    ano_modelo = models.PositiveSmallIntegerField(
        "ano do modelo", validators=[MinValueValidator(1900)]
    )
    cor = models.CharField(
        "cor", max_length=20, choices=Cor.choices
    )
    combustivel = models.CharField(
        "combustível", max_length=20, choices=Combustivel.choices
    )
    cambio = models.CharField(
        "câmbio", max_length=20, choices=Cambio.choices
    )
    quilometragem = models.PositiveIntegerField()
    observacoes = models.TextField("observações", blank=True)

    data_entrada = models.DateField("data de entrada")
    valor_entrada = models.DecimalField(
        "valor de entrada",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    preco_anunciado = models.DecimalField(
        "preço anunciado",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    data_venda = models.DateField("data da venda", null=True, blank=True)
    valor_venda = models.DecimalField(
        "valor de venda",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    situacao = models.CharField(
        "situação",
        max_length=15,
        choices=Situacao.choices,
        default=Situacao.EM_PREPARACAO,
    )

    criado_em = models.DateTimeField("criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "veículo"
        verbose_name_plural = "veículos"
        ordering = ["-criado_em"]
        permissions = [
            ("change_vehicle_status", "Can change vehicle status"),
            ("change_vehicle_price", "Can change advertised vehicle price"),
            ("delete_vehicle_photo", "Can delete vehicle photos"),
            ("view_inventory_analytics", "Can view inventory analytics"),
        ]

    def __str__(self):
        return f"{self.modelo} - {self.placa}"
    
    def clean(self):
        super().clean()
        if self.situacao != self.Situacao.VENDIDO:
            return
        erros = {}
        if self.data_venda is None:
            erros["data_venda"] = ["Informe a data da venda"]
        if self.valor_venda is None:
            erros["valor_venda"] = ["Informe o valor da venda"]
        if erros:
            raise ValidationError(erros)