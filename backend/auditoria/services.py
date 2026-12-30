from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.db.models.fields.files import FieldFile

from .models import RegistroAuditoria


SENSITIVE_FIELDS = {
    "password",
    "password1",
    "password2",
    "secret",
    "token",
    "access_token",
    "refresh_token",
}


def _json_value(value):
    if isinstance(value, FieldFile):
        return value.name
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    return value


def snapshot(instance):
    values = {}
    for field in instance._meta.concrete_fields:
        if field.name in SENSITIVE_FIELDS:
            continue
        values[field.name] = _json_value(
            getattr(instance, field.attname)
        )
    if instance.pk and instance._meta.label == "accounts.User":
        values["groups"] = list(
            instance.groups.order_by("name").values_list("name", flat=True)
        )
    elif instance.pk and instance._meta.label == "auth.Group":
        values["permissions"] = list(
            instance.permissions.order_by(
                "content_type__app_label", "codename"
            ).values_list(
                "content_type__app_label", "codename"
            )
        )
    return values


def record_change(actor, instance, action, before=None, extra_changes=None):
    after = snapshot(instance)
    if action == RegistroAuditoria.Acao.CRIACAO:
        changes = {"after": after}
    elif action == RegistroAuditoria.Acao.EXCLUSAO:
        changes = {"before": before or after}
    else:
        old_values = before or {}
        changes = {
            field: {"before": old_values.get(field), "after": value}
            for field, value in after.items()
            if old_values.get(field) != value
        }

    if extra_changes:
        changes.update(extra_changes)
    if action == RegistroAuditoria.Acao.ALTERACAO and not changes:
        return None

    username = actor.get_username() if actor else "system"
    full_name = getattr(actor, "full_name", "") if actor else ""
    actor_exists = (
        actor is not None
        and actor.__class__._default_manager.filter(pk=actor.pk).exists()
    )
    return RegistroAuditoria.objects.create(
        responsavel=actor if actor_exists else None,
        responsavel_username=username,
        responsavel_nome=full_name or username,
        entidade=instance._meta.label,
        identificador=str(instance.pk),
        acao=action,
        alteracoes=changes,
    )
