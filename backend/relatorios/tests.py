from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.http import QueryDict
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from estoque.models import EntradaEstoque, Marca, Modelo, Veiculo
from relatorios.filters import EstoqueAtualFilter, EstoqueGeralFilter
from relatorios.services.estoque_service import (
    get_current_inventory_report,
    get_general_inventory_report,
)
from relatorios.services.pdf_engine import render_pdf
from relatorios.templatetags.relatorios_format import br_number


class ReportFormattingTests(SimpleTestCase):
    def test_formats_grouped_brazilian_numbers(self):
        self.assertEqual(br_number(1234567), "1.234.567")
        self.assertEqual(br_number(Decimal("1234567.89"), 2), "1.234.567,89")

    def test_pdf_engine_returns_pdf_bytes(self):
        pdf = render_pdf("<html><body>Teste de PDF</body></html>")

        self.assertTrue(pdf.startswith(b"%PDF"))


class RelatorioFilterTests(TestCase):
    def setUp(self):
        self.vehicle_index = 0
        honda = Marca.objects.create(nome="Honda")
        toyota = Marca.objects.create(nome="Toyota")
        self.civic = Modelo.objects.create(marca=honda, nome="Civic")
        self.corolla = Modelo.objects.create(marca=toyota, nome="Corolla")

    def create_vehicle(
        self,
        plate,
        *,
        model=None,
        status=EntradaEstoque.Situacao.DISPONIVEL,
        model_year=2025,
        entry_date=date(2025, 1, 15),
        entry_amount="90000.00",
        advertised_price="100000.00",
        sale_amount="98000.00",
        sale_date=None,
    ):
        values = {
            "placa": plate,
            "modelo": model or self.civic,
            "versao": "Touring",
            "chassi": f"9BWZZZ377VT{self.vehicle_index:04d}AB",
            "renavam": f"{self.vehicle_index:011d}",
            "ano_fabricacao": model_year - 1,
            "ano_modelo": model_year,
            "cor": Veiculo.Cor.PRETA,
            "combustivel": Veiculo.Combustivel.FLEX,
            "cambio": Veiculo.Cambio.AUTOMATICO,
            "quilometragem": 1000,
        }
        if sale_date is not None:
            values["data_venda"] = sale_date
            values["valor_venda"] = sale_amount
        self.vehicle_index += 1
        vehicle = Veiculo.objects.create(**values)
        return EntradaEstoque.objects.create(
            veiculo=vehicle,
            data_entrada=entry_date,
            valor_aquisicao=entry_amount,
            preco_anunciado=advertised_price,
            situacao=status,
            encerrada=status
            in (
                EntradaEstoque.Situacao.VENDIDO,
                EntradaEstoque.Situacao.RETIRADO,
            ),
            data_saida=sale_date,
        )

    def authenticate_with_inventory_permission(self):
        user = get_user_model().objects.create_user(
            username="report-user",
            full_name="Usuário de relatórios",
            password="test-password",
        )
        permission = Permission.objects.get(
            content_type__app_label="estoque",
            codename="view_inventory_analytics",
        )
        user.user_permissions.add(permission)
        self.client.force_login(user)

    def test_current_report_defaults_to_active_statuses(self):
        active_statuses = (
            EntradaEstoque.Situacao.EM_PREPARACAO,
            EntradaEstoque.Situacao.DISPONIVEL,
            EntradaEstoque.Situacao.RESERVADO,
        )
        for index, status in enumerate(active_statuses):
            self.create_vehicle(f"ABC123{index}", status=status)
        self.create_vehicle("XYZ1234", status=EntradaEstoque.Situacao.VENDIDO)
        self.create_vehicle("DEF1235", status=EntradaEstoque.Situacao.RETIRADO)

        report_filter = EstoqueAtualFilter(
            data=QueryDict(""), queryset=EntradaEstoque.objects.all()
        )

        self.assertTrue(report_filter.is_valid())
        self.assertEqual(report_filter.qs.count(), 3)

    def test_status_filter_accepts_multiple_values(self):
        available = self.create_vehicle("ABC1234")
        reserved = self.create_vehicle(
            "ABC1235", status=EntradaEstoque.Situacao.RESERVADO
        )
        self.create_vehicle(
            "ABC1236", status=EntradaEstoque.Situacao.EM_PREPARACAO
        )
        params = QueryDict(
            "situacao=disponivel&situacao=reservado"
        )

        report_filter = EstoqueAtualFilter(
            data=params, queryset=EntradaEstoque.objects.all()
        )

        self.assertTrue(report_filter.is_valid())
        self.assertSetEqual(
            set(report_filter.qs.values_list("pk", flat=True)),
            {available.pk, reserved.pk},
        )

    def test_text_and_ranges_filter_brand_model_and_vehicle_fields(self):
        matching = self.create_vehicle(
            "ABC1234",
            model=self.civic,
            model_year=2024,
            entry_date=date(2024, 5, 10),
            advertised_price="110000.00",
        )
        self.create_vehicle(
            "XYZ1234",
            model=self.corolla,
            model_year=2025,
            entry_date=date(2025, 5, 10),
            advertised_price="120000.00",
        )
        params = QueryDict(
            "busca=hon&ano_min=2024&ano_max=2024&"
            "data_entrada_de=2024-01-01&data_entrada_ate=2024-12-31&"
            "preco_min=100000&preco_max=115000"
        )

        report_filter = EstoqueAtualFilter(
            data=params, queryset=EntradaEstoque.objects.all()
        )

        self.assertTrue(report_filter.is_valid())
        self.assertEqual(list(report_filter.qs), [matching])

    def test_text_search_matches_model_name(self):
        matching = self.create_vehicle("ABC1234", model=self.civic)
        self.create_vehicle("XYZ1234", model=self.corolla)

        report_filter = EstoqueAtualFilter(
            data=QueryDict("busca=civi"), queryset=EntradaEstoque.objects.all()
        )

        self.assertTrue(report_filter.is_valid())
        self.assertEqual(list(report_filter.qs), [matching])

    def test_general_report_defaults_to_all_statuses(self):
        vehicles = []
        for index, status in enumerate(EntradaEstoque.Situacao.values):
            sale_date = (
                date(2025, 1, 15)
                if status == EntradaEstoque.Situacao.VENDIDO
                else None
            )
            vehicles.append(
                self.create_vehicle(
                    f"ABC123{index}", status=status, sale_date=sale_date
                )
            )

        report_filter = EstoqueGeralFilter(
            data=QueryDict(""), queryset=EntradaEstoque.objects.all()
        )

        self.assertTrue(report_filter.is_valid())
        self.assertSetEqual(
            set(report_filter.qs.values_list("pk", flat=True)),
            {vehicle.pk for vehicle in vehicles},
        )

    def test_general_report_accepts_all_statuses_and_sale_date_range(self):
        sold_in_range = self.create_vehicle(
            "ABC1234",
            status=EntradaEstoque.Situacao.VENDIDO,
            sale_date=date(2025, 3, 10),
        )
        self.create_vehicle(
            "ABC1235",
            status=EntradaEstoque.Situacao.VENDIDO,
            sale_date=date(2025, 8, 10),
        )
        self.create_vehicle(
            "ABC1236", status=EntradaEstoque.Situacao.RETIRADO
        )
        params = QueryDict(
            "data_saida_de=2025-03-01&data_saida_ate=2025-03-31"
        )

        report_filter = EstoqueGeralFilter(
            data=params, queryset=EntradaEstoque.objects.all()
        )

        self.assertTrue(report_filter.is_valid())
        self.assertEqual(list(report_filter.qs), [sold_in_range])

    def test_current_report_aggregates_the_filtered_vehicles(self):
        available = self.create_vehicle(
            "ABC1234",
            entry_amount="90000.00",
            advertised_price="120000.00",
        )
        reserved = self.create_vehicle(
            "ABC1235",
            status=EntradaEstoque.Situacao.RESERVADO,
            entry_amount="50000.00",
            advertised_price=None,
        )
        self.create_vehicle(
            "ABC1236",
            status=EntradaEstoque.Situacao.VENDIDO,
            entry_amount="200000.00",
            advertised_price="250000.00",
        )

        report = get_current_inventory_report(
            QueryDict("situacao=disponivel&situacao=reservado")
        )

        self.assertSetEqual(
            {vehicle.pk for vehicle in report["vehicles"]},
            {available.pk, reserved.pk},
        )
        self.assertEqual(
            report["summary"],
            {
                "quantidade": 2,
                "total_entrada": Decimal("140000.00"),
                "total_anunciado": Decimal("120000.00"),
            },
        )

    def test_general_report_totals_only_sales_and_null_values_as_zero(self):
        self.create_vehicle(
            "ABC1234",
            entry_amount="90000.00",
            advertised_price=None,
        )
        sold = self.create_vehicle(
            "ABC1235",
            status=EntradaEstoque.Situacao.VENDIDO,
            entry_amount="50000.00",
            advertised_price="70000.00",
            sale_amount="65000.00",
            sale_date=date(2025, 2, 1),
        )
        retired = self.create_vehicle(
            "ABC1236",
            status=EntradaEstoque.Situacao.RETIRADO,
            entry_amount="30000.00",
            advertised_price="40000.00",
        )
        retired.veiculo.valor_venda = Decimal("99999.00")
        retired.veiculo.save(update_fields=("valor_venda",))

        report = get_general_inventory_report()

        self.assertEqual(report["summary"]["quantidade"], 3)
        self.assertEqual(
            report["summary"]["total_entrada"], Decimal("170000.00")
        )
        self.assertEqual(
            report["summary"]["total_anunciado"], Decimal("110000.00")
        )
        self.assertEqual(
            report["summary"]["total_venda"], Decimal("65000.00")
        )
        self.assertIn(sold, report["vehicles"])

    def test_empty_report_returns_zero_totals(self):
        report = get_current_inventory_report()

        self.assertEqual(
            report["summary"],
            {
                "quantidade": 0,
                "total_entrada": Decimal("0.00"),
                "total_anunciado": Decimal("0.00"),
            },
        )
        self.assertEqual(list(report["vehicles"]), [])

    @patch("relatorios.views.render_pdf", return_value=b"%PDF-test")
    def test_current_report_view_returns_inline_pdf(self, render_pdf):
        self.authenticate_with_inventory_permission()
        self.create_vehicle("ABC1234")

        response = self.client.get(reverse("relatorios:estoque-atual"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(
            response["Content-Disposition"],
            'inline; filename="estoque-atual.pdf"',
        )
        rendered_html = render_pdf.call_args.args[0]
        self.assertIn("Estoque atual", rendered_html)
        self.assertIn("ABC1234", rendered_html)
        self.assertIn("Filtros aplicados", rendered_html)
        self.assertIn("Disponível", rendered_html)
        self.assertIn("Total investido", rendered_html)

    @patch("relatorios.views.render_pdf", return_value=b"%PDF-test")
    def test_general_report_view_returns_inline_pdf(self, render_pdf):
        self.authenticate_with_inventory_permission()
        self.create_vehicle(
            "ABC1234",
            status=EntradaEstoque.Situacao.VENDIDO,
            sale_date=date(2025, 2, 1),
        )

        response = self.client.get(reverse("relatorios:estoque-geral"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(
            response["Content-Disposition"],
            'inline; filename="estoque-geral.pdf"',
        )
        rendered_html = render_pdf.call_args.args[0]
        self.assertIn("Relatório geral de veículos", rendered_html)
        self.assertIn("Data de saída", rendered_html)
        self.assertIn("Total vendido", rendered_html)

    def test_report_views_require_authentication(self):
        response = self.client.get(reverse("relatorios:estoque-atual"))

        self.assertEqual(response.status_code, 302)

    def test_report_views_require_inventory_analytics_permission(self):
        user = get_user_model().objects.create_user(
            username="without-report-permission",
            full_name="Usuário sem permissão",
            password="test-password",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("relatorios:estoque-atual"))

        self.assertEqual(response.status_code, 403)

    def test_employee_group_has_inventory_analytics_permission(self):
        employee_group = Group.objects.get(name="FUNCIONÁRIO")

        self.assertTrue(
            employee_group.permissions.filter(
                content_type__app_label="estoque",
                codename="view_inventory_analytics",
            ).exists()
        )