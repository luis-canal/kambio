from django.urls import path

from . import views

app_name = "relatorios"

urlpatterns = [
    path("estoque/atual/", views.estoque_atual, name="estoque-atual"),
    path("estoque/geral/", views.estoque_geral, name="estoque-geral"),
    path(
        "financeiro/fluxo-caixa/",
        views.fluxo_caixa_financeiro,
        name="fluxo-caixa-financeiro",
    ),
]