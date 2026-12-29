from rest_framework.routers import DefaultRouter

from .views import (
    ClienteViewSet,
    ContatoClienteViewSet,
    EnderecoClienteViewSet,
    InteracaoClienteViewSet,
    OrigemContatoViewSet,
    PerfilRelacionamentoViewSet,
    TipoInteracaoViewSet,
)

router = DefaultRouter()
router.register("clientes", ClienteViewSet, basename="cliente")
router.register(
    "enderecos-clientes",
    EnderecoClienteViewSet,
    basename="endereco-cliente",
)
router.register(
    "contatos-clientes",
    ContatoClienteViewSet,
    basename="contato-cliente",
)
router.register(
    "interacoes-clientes",
    InteracaoClienteViewSet,
    basename="interacao-cliente",
)
router.register(
    "perfis-relacionamento",
    PerfilRelacionamentoViewSet,
    basename="perfil-relacionamento",
)
router.register(
    "origens-contato",
    OrigemContatoViewSet,
    basename="origem-contato",
)
router.register(
    "tipos-interacao",
    TipoInteracaoViewSet,
    basename="tipo-interacao",
)

urlpatterns = router.urls
