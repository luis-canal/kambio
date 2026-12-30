from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from auditoria.models import RegistroAuditoria
from auditoria.services import record_change

from estoque.models import Marca, Modelo, Veiculo
from rest_framework.test import APIClient

from .models import (
    AnexoFinanceiro,
    CategoriaFinanceira,
    ContaFinanceira,
    MovimentacaoCaixa,
    ParcelaFinanceira,
    TituloFinanceiro,
)
from .selectors import fluxo_caixa, resultado_veiculo, saldo_conta
from .services import (
    criar_titulo,
    fechar_periodo,
    registrar_movimentacao,
    transferir_contas,
)


class FinanceiroServiceTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="financeiro",
            full_name="Usuário Financeiro",
            password="Secure-test-password-2026",
        )
        self.despesa, _ = CategoriaFinanceira.objects.get_or_create(
            nome="Serviços",
            natureza=CategoriaFinanceira.Natureza.DESPESA,
            categoria_pai=None,
        )
        self.receita, _ = CategoriaFinanceira.objects.get_or_create(
            nome="Venda de veículos",
            natureza=CategoriaFinanceira.Natureza.RECEITA,
            categoria_pai=None,
        )
        self.conta = ContaFinanceira.objects.create(
            nome="Caixa",
            tipo=ContaFinanceira.Tipo.CAIXA,
            saldo_inicial=Decimal("1000.00"),
            data_saldo_inicial=timezone.localdate(),
        )
        self.hoje = timezone.localdate()

    def criar_titulo(self, *, natureza=None, categoria=None, valor="10000.00", parcelas=None, **extra):
        natureza = natureza or TituloFinanceiro.Natureza.A_PAGAR
        categoria = categoria or (
            self.receita
            if natureza == TituloFinanceiro.Natureza.A_RECEBER
            else self.despesa
        )
        parcelas = parcelas or [
            {
                "valor": Decimal(valor),
                "data_vencimento": self.hoje,
            }
        ]
        return criar_titulo(
            dados={
                "descricao": "Lançamento de teste",
                "natureza": natureza,
                "categoria_id": categoria.pk,
                "valor": Decimal(valor),
                "data_competencia": self.hoje,
                "data_emissao": self.hoje,
                **extra,
            },
            parcelas=parcelas,
            responsavel=self.usuario,
        )

    def registrar_baixa(self, parcela, valor, *, tipo=MovimentacaoCaixa.Tipo.SAIDA):
        return registrar_movimentacao(
            tipo=tipo,
            valor=Decimal(valor),
            data=self.hoje,
            conta_id=self.conta.pk,
            forma_pagamento=MovimentacaoCaixa.FormaPagamento.PIX,
            alocacoes=[{"parcela_id": parcela.pk, "valor": Decimal(valor)}],
            responsavel=self.usuario,
        )

    def test_partial_payments_drive_installment_status_and_account_balance(self):
        titulo = self.criar_titulo()
        parcela = titulo.parcelas.get()

        self.registrar_baixa(parcela, "4000.00")
        parcela.refresh_from_db()
        self.assertEqual(parcela.situacao, ParcelaFinanceira.Situacao.PARCIAL)
        self.assertEqual(parcela.saldo_aberto, Decimal("6000.00"))

        self.registrar_baixa(parcela, "6000.00")
        parcela.refresh_from_db()
        self.assertEqual(parcela.situacao, ParcelaFinanceira.Situacao.LIQUIDADA)
        self.assertEqual(parcela.saldo_aberto, Decimal("0.00"))
        self.assertEqual(saldo_conta(self.conta), Decimal("-9000.00"))

    def test_rejects_installment_total_that_differs_from_title_amount(self):
        with self.assertRaises(ValidationError):
            self.criar_titulo(
                valor="10000.00",
                parcelas=[
                    {
                        "valor": Decimal("9000.00"),
                        "data_vencimento": self.hoje,
                    }
                ],
            )

    def test_rejects_category_of_wrong_nature(self):
        with self.assertRaises(ValidationError):
            self.criar_titulo(
                natureza=TituloFinanceiro.Natureza.A_RECEBER,
                categoria=self.despesa,
            )

    def test_rejects_allocations_above_installment_balance(self):
        parcela = self.criar_titulo().parcelas.get()
        self.registrar_baixa(parcela, "7000.00")
        with self.assertRaises(ValidationError):
            self.registrar_baixa(parcela, "3000.01")

    def test_idempotent_title_creation_returns_existing_title(self):
        dados_extra = {"chave_idempotencia": "venda-2026-001"}
        primeiro = self.criar_titulo(**dados_extra)
        repetido = self.criar_titulo(**dados_extra)
        self.assertEqual(primeiro.pk, repetido.pk)
        self.assertEqual(TituloFinanceiro.objects.count(), 1)

    def test_idempotent_movement_creation_returns_existing_movement(self):
        parcela = self.criar_titulo().parcelas.get()
        dados = {
            "tipo": MovimentacaoCaixa.Tipo.SAIDA,
            "valor": Decimal("100.00"),
            "data": self.hoje,
            "conta_id": self.conta.pk,
            "forma_pagamento": MovimentacaoCaixa.FormaPagamento.PIX,
            "alocacoes": [
                {"parcela_id": parcela.pk, "valor": Decimal("100.00")}
            ],
            "responsavel": self.usuario,
            "chave_idempotencia": "baixa-unica",
        }
        primeiro = registrar_movimentacao(**dados)
        repetido = registrar_movimentacao(**dados)
        self.assertEqual(primeiro.pk, repetido.pk)
        self.assertEqual(MovimentacaoCaixa.objects.count(), 1)

    def test_internal_transfer_changes_account_balances_not_operating_flow(self):
        destino = ContaFinanceira.objects.create(
            nome="Banco",
            tipo=ContaFinanceira.Tipo.BANCARIA,
            data_saldo_inicial=self.hoje,
        )
        transferencia = transferir_contas(
            conta_origem_id=self.conta.pk,
            conta_destino_id=destino.pk,
            valor=Decimal("200.00"),
            data=self.hoje,
            forma_pagamento=MovimentacaoCaixa.FormaPagamento.TRANSFERENCIA,
            responsavel=self.usuario,
        )
        self.assertEqual(transferencia.movimentacoes.count(), 2)
        self.assertEqual(saldo_conta(self.conta), Decimal("800.00"))
        self.assertEqual(saldo_conta(destino), Decimal("200.00"))
        fluxo = fluxo_caixa(data_inicio=self.hoje, data_fim=self.hoje)
        self.assertEqual(fluxo["total_entradas"], Decimal("0.00"))
        self.assertEqual(fluxo["total_saidas"], Decimal("0.00"))

    def test_closed_period_rejects_new_effective_movement(self):
        parcela = self.criar_titulo().parcelas.get()
        fechar_periodo(
            ano=self.hoje.year,
            mes=self.hoje.month,
            responsavel=self.usuario,
        )
        with self.assertRaises(ValidationError):
            self.registrar_baixa(parcela, "100.00")

    def test_vehicle_result_separates_contracts_from_cash_settlements(self):
        marca = Marca.objects.create(nome="Marca Financeira")
        modelo = Modelo.objects.create(marca=marca, nome="Modelo Financeiro")
        veiculo = Veiculo.objects.create(modelo=modelo)
        self.criar_titulo(
            veiculo_id=veiculo.pk,
            valor="5000.00",
        )
        receita = self.criar_titulo(
            natureza=TituloFinanceiro.Natureza.A_RECEBER,
            veiculo_id=veiculo.pk,
            valor="12000.00",
            valor_bruto=Decimal("12500.00"),
        )
        self.registrar_baixa(
            receita.parcelas.get(),
            "4000.00",
            tipo=MovimentacaoCaixa.Tipo.ENTRADA,
        )

        resultado = resultado_veiculo(veiculo)
        self.assertEqual(resultado["custos_contratados"], Decimal("5000.00"))
        self.assertEqual(resultado["receita_contratada"], Decimal("12000.00"))
        self.assertEqual(resultado["receita_negociada"], Decimal("12500.00"))
        self.assertEqual(resultado["descontos"], Decimal("500.00"))
        self.assertEqual(resultado["resultado_bruto"], Decimal("7000.00"))
        self.assertEqual(resultado["receita_recebida"], Decimal("4000.00"))
        self.assertEqual(resultado["receita_pendente"], Decimal("8000.00"))

    def test_attachment_audit_stores_file_name_as_json(self):
        titulo = self.criar_titulo()
        anexo = AnexoFinanceiro.objects.create(
            titulo=titulo,
            arquivo="financeiro/2026/12/comprovante.pdf",
            nome="comprovante.pdf",
            enviado_por=self.usuario,
        )
        registro = record_change(
            self.usuario,
            anexo,
            RegistroAuditoria.Acao.CRIACAO,
        )
        self.assertEqual(
            registro.alteracoes["after"]["arquivo"],
            "financeiro/2026/12/comprovante.pdf",
        )

    def test_idempotency_key_cannot_be_reused_with_different_value(self):
        self.criar_titulo(chave_idempotencia="venda-idempotente")
        with self.assertRaises(ValidationError):
            self.criar_titulo(
                valor="9000.00",
                parcelas=[
                    {
                        "valor": Decimal("9000.00"),
                        "data_vencimento": self.hoje,
                    }
                ],
                chave_idempotencia="venda-idempotente",
            )


class FinanceiroApiTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_superuser(
            username="admin-financeiro",
            full_name="Administradora Financeira",
            password="Secure-test-password-2026",
        )
        self.cliente = APIClient()
        self.cliente.force_authenticate(self.usuario)
        self.categoria, _ = CategoriaFinanceira.objects.get_or_create(
            nome="Venda de veículos",
            natureza=CategoriaFinanceira.Natureza.RECEITA,
            categoria_pai=None,
        )
        self.conta = ContaFinanceira.objects.create(
            nome="Banco API",
            tipo=ContaFinanceira.Tipo.BANCARIA,
            data_saldo_inicial=timezone.localdate(),
        )

    def test_title_and_partial_receipt_appear_in_cash_flow(self):
        hoje = timezone.localdate()
        titulo_response = self.cliente.post(
            "/api/v1/financeiro/titulos/",
            {
                "descricao": "Venda de veículo",
                "natureza": TituloFinanceiro.Natureza.A_RECEBER,
                "categoria": self.categoria.pk,
                "valor": "1000.00",
                "data_competencia": hoje.isoformat(),
                "data_emissao": hoje.isoformat(),
                "parcelas_para_criar": [
                    {
                        "valor": "1000.00",
                        "data_vencimento": hoje.isoformat(),
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(titulo_response.status_code, 201)
        parcela_id = titulo_response.data["parcelas"][0]["id"]

        movimentacao_response = self.cliente.post(
            "/api/v1/financeiro/registrar-movimentacao/",
            {
                "tipo": MovimentacaoCaixa.Tipo.ENTRADA,
                "valor": "400.00",
                "data": hoje.isoformat(),
                "conta": self.conta.pk,
                "forma_pagamento": MovimentacaoCaixa.FormaPagamento.PIX,
                "alocacoes": [
                    {"parcela_id": parcela_id, "valor": "400.00"}
                ],
            },
            format="json",
        )
        self.assertEqual(movimentacao_response.status_code, 201)
        self.assertEqual(
            movimentacao_response.data["valor"],
            "400.00",
        )

        fluxo_response = self.cliente.get(
            "/api/v1/financeiro/fluxo-caixa/",
            {
                "data_inicio": hoje.isoformat(),
                "data_fim": hoje.isoformat(),
            },
        )
        self.assertEqual(fluxo_response.status_code, 200)
        self.assertEqual(
            fluxo_response.data["total_entradas"],
            Decimal("400.00"),
        )
        self.assertEqual(
            fluxo_response.data["total_saidas"],
            Decimal("0.00"),
        )

    def test_financial_monthly_report_returns_pdf(self):
        self.cliente.force_login(self.usuario)
        response = self.cliente.get("/relatorios/financeiro/fluxo-caixa/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

