import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.CharField("nome completo", max_length=150)

    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        verbose_name = "funcionário"
        verbose_name_plural = "funcionários"

    def __str__(self):
        return self.full_name or self.username


class RegistroDesbloqueioAcesso(models.Model):
    administrador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="desbloqueios_acesso",
    )
    administrador_username = models.CharField(max_length=150)
    administrador_nome = models.CharField(max_length=150)
    usuario_username = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    tentativas_removidas = models.PositiveIntegerField()
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-criado_em",)
        verbose_name = "desbloqueio manual de acesso"
        verbose_name_plural = "desbloqueios manuais de acesso"

    def __str__(self):
        return (
            f"Desbloqueio de {self.usuario_username} "
            f"({self.ip_address or 'IP desconhecido'})"
        )
