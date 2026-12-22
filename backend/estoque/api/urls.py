from rest_framework.routers import DefaultRouter

from .views import (
    EntradaEstoqueViewSet,
    MarcaViewSet,
    ModeloViewSet,
    MovimentacaoEstoqueViewSet,
    VeiculoViewSet,
)

router = DefaultRouter()
router.register("marcas", MarcaViewSet, basename="marca")
router.register("modelos", ModeloViewSet, basename="modelo")
router.register("veiculos", VeiculoViewSet, basename="veiculo")
router.register("entradas-estoque", EntradaEstoqueViewSet, basename="entrada-estoque")
router.register(
    "movimentacoes-estoque",
    MovimentacaoEstoqueViewSet,
    basename="movimentacao-estoque",
)

urlpatterns = router.urls
