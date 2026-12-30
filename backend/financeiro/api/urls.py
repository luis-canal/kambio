from rest_framework.routers import DefaultRouter

from django.urls import path

from .views import (
    AnexoFinanceiroViewSet,
    CategoriaFinanceiraViewSet,
    ContaFinanceiraViewSet,
    ContasAbertasViewSet,
    FechamentoFinanceiroViewSet,
    FluxoCaixaViewSet,
    FluxoFuturoViewSet,
    MovimentacaoCaixaViewSet,
    RegistrarMovimentacaoViewSet,
    ResultadoVeiculoViewSet,
    SaldosContasViewSet,
    TituloFinanceiroViewSet,
    TransferenciaContaViewSet,
)

app_name = "financeiro"
router = DefaultRouter()
router.register("categorias", CategoriaFinanceiraViewSet, basename="categoria")
router.register("titulos", TituloFinanceiroViewSet, basename="titulo")
router.register("contas", ContaFinanceiraViewSet, basename="conta")
router.register(
    "movimentacoes",
    MovimentacaoCaixaViewSet,
    basename="movimentacao",
)
router.register(
    "registrar-movimentacao",
    RegistrarMovimentacaoViewSet,
    basename="registrar-movimentacao",
)
router.register(
    "transferencias",
    TransferenciaContaViewSet,
    basename="transferencia",
)
router.register(
    "fechamentos",
    FechamentoFinanceiroViewSet,
    basename="fechamento",
)
router.register("anexos", AnexoFinanceiroViewSet, basename="anexo")
router.register("saldos", SaldosContasViewSet, basename="saldos")
router.register("fluxo-caixa", FluxoCaixaViewSet, basename="fluxo-caixa")
router.register(
    "fluxo-futuro",
    FluxoFuturoViewSet,
    basename="fluxo-futuro",
)
router.register("contas-abertas", ContasAbertasViewSet, basename="contas-abertas")
router.register(
    "veiculos",
    ResultadoVeiculoViewSet,
    basename="resultado-veiculo",
)

urlpatterns = router.urls
