from django.conf import settings
from django.db import models


class RegistroAuditoria(models.Model):
    class Acao(models.TextChoices):
        CRIACAO = "create", "Criação"
        ALTERACAO = "update", "Alteração"
        EXCLUSAO = "delete", "Exclusão"

    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registros_auditoria",
    )
    responsavel_username = models.CharField(max_length=150)
    responsavel_nome = models.CharField(max_length=150)
    entidade = models.CharField(max_length=100)
    identificador = models.CharField(max_length=64)
    acao = models.CharField(max_length=10, choices=Acao.choices)
    alteracoes = models.JSONField(default=dict)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-criado_em",)
        verbose_name = "registro de auditoria"
        verbose_name_plural = "registros de auditoria"

    def __str__(self):
        return f"{self.entidade} {self.identificador}: {self.acao}"
