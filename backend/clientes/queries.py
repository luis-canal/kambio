from django.db.models import OuterRef, Subquery

from .models import InteracaoCliente


def anotar_ultima_interacao(queryset):
    ultima_interacao = InteracaoCliente.objects.filter(
        cliente_id=OuterRef("pk")
    ).order_by("-data_hora", "-pk")
    return queryset.annotate(
        ultimo_contato_data_hora=Subquery(
            ultima_interacao.values("data_hora")[:1]
        ),
        proximo_contato_data_hora=Subquery(
            ultima_interacao.values("proximo_contato")[:1]
        ),
        responsavel_ultimo_contato_id=Subquery(
            ultima_interacao.values("responsavel_id")[:1]
        ),
        responsavel_ultimo_contato_nome=Subquery(
            ultima_interacao.values("responsavel__full_name")[:1]
        ),
    )
