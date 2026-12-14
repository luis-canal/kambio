from rest_framework.routers import DefaultRouter

from .views import MarcaViewSet, ModeloViewSet, VeiculoViewSet

router = DefaultRouter()
router.register("marcas", MarcaViewSet, basename="marca")
router.register("modelos", ModeloViewSet, basename="modelo")
router.register("veiculos", VeiculoViewSet, basename="veiculo")

urlpatterns = router.urls
