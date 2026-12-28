import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.db import models, transaction
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone


class PerfilRelacionamento(models.Model):
    nome = models.CharField("nome", max_length=80)
    descricao = models.TextField("descrição", blank=True)
    ativo = models.BooleanField("ativo", default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "perfil de relacionamento"
        verbose_name_plural = "perfis de relacionamento"
        constraints = [
            models.UniqueConstraint(
                Lower("nome"),
                name="perfil_rel_nome_unico",
                violation_error_message=(
                    "Já existe um perfil de relacionamento com este nome."
                ),
            )
        ]

    def __str__(self):
        return self.nome


class OrigemContato(models.Model):
    nome = models.CharField("nome", max_length=80)
    ativo = models.BooleanField("ativo", default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "origem do contato"
        verbose_name_plural = "origens do contato"
        constraints = [
            models.UniqueConstraint(
                Lower("nome"),
                name="origem_contato_nome_unico",
                violation_error_message=(
                    "Já existe uma origem de contato com este nome."
                ),
            )
        ]

    def __str__(self):
        return self.nome


class TipoInteracao(models.Model):
    nome = models.CharField("nome", max_length=80)
    ativo = models.BooleanField("ativo", default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "tipo de interação"
        verbose_name_plural = "tipos de interação"
        constraints = [
            models.UniqueConstraint(
                Lower("nome"),
                name="tipo_interacao_nome_unico",
                violation_error_message=(
                    "Já existe um tipo de interação com este nome."
                ),
            )
        ]

    def __str__(self):
        return self.nome


class ClienteQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError(
            "Clientes não podem ser excluídos; desative o cadastro."
        )


class Cliente(models.Model):
    class TipoPessoa(models.TextChoices):
        FISICA = "fisica", "Pessoa física"
        JURIDICA = "juridica", "Pessoa jurídica"

    tipo_pessoa = models.CharField(
        "tipo de pessoa",
        max_length=10,
        choices=TipoPessoa.choices,
    )
    nome = models.CharField("nome", max_length=150)
    nome_fantasia = models.CharField(
        "nome fantasia",
        max_length=150,
        blank=True,
    )
    documento = models.CharField(
        "CPF/CNPJ",
        max_length=18,
        blank=True,
    )
    data_nascimento = models.DateField(
        "data de nascimento",
        null=True,
        blank=True,
    )
    observacoes = models.TextField("observações", blank=True)
    origem_contato = models.ForeignKey(
        OrigemContato,
        verbose_name="origem do contato",
        related_name="clientes",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    perfis = models.ManyToManyField(
        PerfilRelacionamento,
        verbose_name="perfis de relacionamento",
        related_name="clientes",
        through="VinculoPerfilCliente",
        blank=True,
    )
    ativo = models.BooleanField("ativo", default=True)
    criado_em = models.DateTimeField("criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("atualizado em", auto_now=True)

    objects = ClienteQuerySet.as_manager()

    class Meta:
        ordering = ["nome", "id"]
        verbose_name = "cliente"
        verbose_name_plural = "clientes"
        constraints = [
            models.UniqueConstraint(
                Lower("documento"),
                condition=~Q(documento=""),
                name="cliente_documento_unico",
                violation_error_message=(
                    "Já existe um cliente com este CPF/CNPJ."
                ),
            )
        ]

    def __str__(self):
        return self.nome

    @staticmethod
    def normalizar_documento(valor):
        if not valor:
            return ""
        return re.sub(r"[\s./-]", "", valor).upper()

    @staticmethod
    def _calcular_digito_verificador(digitos, pesos):
        soma = sum(
            (ord(caractere) - ord("0")) * peso
            for caractere, peso in zip(digitos, pesos)
        )
        resto = soma % 11
        return "0" if resto < 2 else str(11 - resto)

    @classmethod
    def _cpf_valido(cls, documento):
        if not re.fullmatch(r"[0-9]{11}", documento):
            return False
        if len(set(documento)) == 1:
            return False

        primeiro = cls._calcular_digito_verificador(
            documento[:9], range(10, 1, -1)
        )
        segundo = cls._calcular_digito_verificador(
            documento[:10], range(11, 1, -1)
        )
        return documento[-2:] == primeiro + segundo

    @classmethod
    def _cnpj_valido(cls, documento):
        if not re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", documento):
            return False
        if len(set(documento)) == 1:
            return False

        primeiro = cls._calcular_digito_verificador(
            documento[:12], (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
        )
        segundo = cls._calcular_digito_verificador(
            documento[:12] + primeiro,
            (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2),
        )
        return documento[-2:] == primeiro + segundo

    def clean_fields(self, exclude=None):
        self.documento = self.normalizar_documento(self.documento)
        return super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        erros = {}

        if (
            self.tipo_pessoa == self.TipoPessoa.FISICA
            and self.nome_fantasia
        ):
            erros["nome_fantasia"] = (
                "Nome fantasia está disponível somente para pessoa jurídica."
            )
        if (
            self.tipo_pessoa == self.TipoPessoa.JURIDICA
            and self.data_nascimento
        ):
            erros["data_nascimento"] = (
                "Data de nascimento está disponível somente para pessoa física."
            )

        origem_ativa = None
        if self.origem_contato_id:
            origem_ativa = (
                OrigemContato.objects.filter(pk=self.origem_contato_id)
                .values_list("ativo", flat=True)
                .first()
            )
        if origem_ativa is False:
            origem_anterior_id = None
            if self.pk:
                origem_anterior_id = (
                    type(self)
                    .objects.filter(pk=self.pk)
                    .values_list("origem_contato_id", flat=True)
                    .first()
                )
            if origem_anterior_id != self.origem_contato_id:
                erros["origem_contato"] = (
                    "Não é possível vincular uma origem de contato inativa."
                )

        if not self.documento:
            if erros:
                raise ValidationError(erros)
            return

        if self.tipo_pessoa == self.TipoPessoa.FISICA:
            documento_valido = self._cpf_valido(self.documento)
            nome_documento = "CPF"
        elif self.tipo_pessoa == self.TipoPessoa.JURIDICA:
            documento_valido = self._cnpj_valido(self.documento)
            nome_documento = "CNPJ"
        else:
            if erros:
                raise ValidationError(erros)
            return

        if not documento_valido:
            erros["documento"] = (
                f"Informe um {nome_documento} válido para o tipo "
                "de pessoa selecionado."
            )
        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        self.documento = self.normalizar_documento(self.documento)
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Clientes não podem ser excluídos; desative o cadastro."
        )


class EnderecoCliente(models.Model):
    cliente = models.OneToOneField(
        Cliente,
        verbose_name="cliente",
        related_name="endereco",
        on_delete=models.PROTECT,
    )
    cep = models.CharField("CEP", max_length=9, blank=True)
    rua = models.CharField("rua", max_length=150, blank=True)
    numero = models.CharField("número", max_length=20, blank=True)
    complemento = models.CharField("complemento", max_length=100, blank=True)
    bairro = models.CharField("bairro", max_length=100, blank=True)
    cidade = models.CharField("cidade", max_length=100, blank=True)
    estado = models.CharField("estado", max_length=2, blank=True)

    class Meta:
        verbose_name = "endereço do cliente"
        verbose_name_plural = "endereços dos clientes"

    def __str__(self):
        return ", ".join(
            parte
            for parte in (
                self.rua,
                self.numero,
                self.cidade,
                self.estado,
            )
            if parte
        ) or f"Endereço de {self.cliente}"


class ContatoCliente(models.Model):
    class Tipo(models.TextChoices):
        TELEFONE = "telefone", "Telefone"
        EMAIL = "email", "E-mail"

    cliente = models.ForeignKey(
        Cliente,
        verbose_name="cliente",
        related_name="contatos",
        on_delete=models.PROTECT,
    )
    tipo = models.CharField("tipo", max_length=10, choices=Tipo.choices)
    valor = models.CharField("contato", max_length=254)
    descricao = models.CharField("descrição", max_length=80, blank=True)
    principal = models.BooleanField("principal", default=False)

    class Meta:
        ordering = ["-principal", "id"]
        verbose_name = "contato do cliente"
        verbose_name_plural = "contatos dos clientes"
        constraints = [
            models.UniqueConstraint(
                fields=["cliente"],
                condition=Q(principal=True),
                name="contato_principal_unico",
                violation_error_message=(
                    "O cliente já possui um contato principal."
                ),
            )
        ]

    def __str__(self):
        return f"{self.get_tipo_display()}: {self.valor}"

    def clean(self):
        super().clean()
        if self.tipo == self.Tipo.EMAIL and self.valor:
            try:
                EmailValidator()(self.valor)
            except ValidationError as erro:
                raise ValidationError({"valor": erro.messages}) from erro

    def save(self, *args, **kwargs):
        if self.pk:
            cliente_anterior_id = (
                type(self)
                .objects.filter(pk=self.pk)
                .values_list("cliente_id", flat=True)
                .first()
            )
            if (
                cliente_anterior_id is not None
                and cliente_anterior_id != self.cliente_id
            ):
                raise ValidationError(
                    {"cliente": "Não é possível transferir um contato cadastrado."}
                )

        if (
            self.pk
            and kwargs.get("update_fields") is not None
            and "principal" not in kwargs["update_fields"]
        ):
            return super().save(*args, **kwargs)

        with transaction.atomic():
            Cliente.objects.select_for_update().get(pk=self.cliente_id)
            outros_contatos = type(self).objects.filter(
                cliente_id=self.cliente_id
            ).exclude(pk=self.pk)

            if not outros_contatos.exists():
                self.principal = True
            elif not self.principal and not outros_contatos.filter(
                principal=True
            ).exists():
                raise ValidationError(
                    "O cliente precisa manter um contato principal."
                )

            if self.principal:
                outros_contatos.filter(principal=True).update(principal=False)

            return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        cliente_id = (
            type(self)
            .objects.filter(pk=self.pk)
            .values_list("cliente_id", flat=True)
            .first()
        )
        if cliente_id is None:
            return super().delete(*args, **kwargs)

        with transaction.atomic():
            Cliente.objects.select_for_update().get(pk=cliente_id)
            outros_contatos = type(self).objects.filter(
                cliente_id=cliente_id
            ).exclude(pk=self.pk)
            era_principal = (
                type(self)
                .objects.filter(pk=self.pk)
                .values_list("principal", flat=True)
                .first()
            )
            resultado = super().delete(*args, **kwargs)
            if era_principal:
                novo_principal = outros_contatos.order_by("pk").first()
                if novo_principal:
                    type(self).objects.filter(pk=novo_principal.pk).update(
                        principal=True
                    )
            return resultado


class VinculoPerfilCliente(models.Model):
    cliente = models.ForeignKey(
        Cliente,
        verbose_name="cliente",
        related_name="vinculos_perfil",
        on_delete=models.PROTECT,
    )
    perfil = models.ForeignKey(
        PerfilRelacionamento,
        verbose_name="perfil",
        related_name="vinculos_cliente",
        on_delete=models.PROTECT,
    )
    criado_em = models.DateTimeField("associado em", auto_now_add=True)

    class Meta:
        ordering = ["perfil__nome"]
        verbose_name = "perfil do cliente"
        verbose_name_plural = "perfis dos clientes"
        constraints = [
            models.UniqueConstraint(
                fields=["cliente", "perfil"],
                name="cliente_perfil_unico",
            )
        ]

    def __str__(self):
        return f"{self.cliente} — {self.perfil}"


class InteracaoCliente(models.Model):
    cliente = models.ForeignKey(
        Cliente,
        verbose_name="cliente",
        related_name="interacoes",
        on_delete=models.PROTECT,
    )
    tipo = models.ForeignKey(
        TipoInteracao,
        verbose_name="tipo",
        related_name="interacoes",
        on_delete=models.PROTECT,
    )
    data_hora = models.DateTimeField(
        "data e hora",
        default=timezone.now,
    )
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="responsável",
        related_name="interacoes_clientes",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    descricao = models.TextField("descrição")
    proximo_contato = models.DateTimeField(
        "próximo contato",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-data_hora", "-id"]
        verbose_name = "interação com cliente"
        verbose_name_plural = "interações com clientes"

    def clean(self):
        super().clean()
        if not self.tipo_id:
            return

        tipo_ativo = (
            TipoInteracao.objects.filter(pk=self.tipo_id)
            .values_list("ativo", flat=True)
            .first()
        )
        if tipo_ativo is not False:
            return

        tipo_anterior_id = None
        if self.pk:
            tipo_anterior_id = (
                type(self)
                .objects.filter(pk=self.pk)
                .values_list("tipo_id", flat=True)
                .first()
            )
        if tipo_anterior_id != self.tipo_id:
            raise ValidationError(
                {
                    "tipo": (
                        "Não é possível vincular um tipo de interação inativo."
                    )
                }
            )

    def __str__(self):
        return f"{self.cliente} — {self.tipo} — {self.data_hora:%d/%m/%Y %H:%M}"
