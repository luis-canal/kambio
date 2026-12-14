from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auditoria.models import RegistroAuditoria
from .models import Marca, Modelo, Veiculo


class StockApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="funcionario",
            full_name="Funcionário de Estoque",
            password="Secure-test-password-2026",
        )
        permissions = Permission.objects.filter(
            content_type__app_label="estoque",
            codename__in=(
                "view_marca",
                "add_marca",
                "view_modelo",
                "view_veiculo",
                "add_veiculo",
                "change_veiculo",
                "delete_veiculo",
            ),
        )
        self.user.user_permissions.add(*permissions)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def create_vehicle(self, *, brand_name="Honda", plate="ABC1234", **kwargs):
        brand, _ = Marca.objects.get_or_create(nome=brand_name)
        model, _ = Modelo.objects.get_or_create(marca=brand, nome="Civic")
        values = {
            "placa": plate,
            "modelo": model,
            "versao": "Touring",
            "chassi": f"9BWZZZ377VT00{plate[-2:]}AB",
            "renavam": "".join(
                character for character in plate if character.isdigit()
            ).zfill(11),
            "ano_fabricacao": 2024,
            "ano_modelo": 2025,
            "cor": Veiculo.Cor.PRETA,
            "combustivel": Veiculo.Combustivel.FLEX,
            "cambio": Veiculo.Cambio.AUTOMATICO,
            "quilometragem": 1000,
            "data_entrada": timezone.localdate(),
            "valor_entrada": "100000.00",
            "situacao": Veiculo.Situacao.DISPONIVEL,
        }
        values.update(kwargs)
        return Veiculo.objects.create(**values)

    def test_lists_use_twenty_item_page_and_problem_details(self):
        for index in range(21):
            Marca.objects.create(nome=f"Marca {index:02d}")

        response = self.client.get("/api/v1/marcas/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 21)
        self.assertEqual(len(response.data["results"]), 20)
        self.assertEqual(response.data["next"].split("page=")[-1], "2")

        self.client.force_authenticate(user=None)
        forbidden = self.client.get("/api/v1/marcas/")
        self.assertEqual(forbidden.status_code, 403)
        self.assertEqual(
            forbidden["Content-Type"].split(";")[0],
            "application/problem+json",
        )
        self.assertEqual(forbidden.data["status"], 403)

    def test_vehicle_filters_search_and_ordering(self):
        self.create_vehicle(
            brand_name="Honda",
            plate="ABC1234",
            versao="Sport",
            ano_modelo=2024,
        )
        self.create_vehicle(
            brand_name="Toyota",
            plate="XYZ5678",
            versao="Hybrid",
            ano_modelo=2025,
        )
        honda = Marca.objects.get(nome="Honda")

        response = self.client.get(
            "/api/v1/veiculos/",
            {
                "marca": honda.pk,
                "situacao": "disponivel",
                "search": "Sport",
                "ordering": "-ano_modelo",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["placa"], "ABC1234")

    def test_vehicle_price_requires_specific_permission(self):
        vehicle = self.create_vehicle()
        response = self.client.patch(
            f"/api/v1/veiculos/{vehicle.pk}/",
            {"preco_anunciado": "120000.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["status"], 403)
        self.assertFalse(
            RegistroAuditoria.objects.filter(
                entidade="estoque.Veiculo",
                identificador=str(vehicle.pk),
            ).exists()
        )

    def test_vehicle_status_requires_specific_permission(self):
        vehicle = self.create_vehicle()
        response = self.client.patch(
            f"/api/v1/veiculos/{vehicle.pk}/",
            {"situacao": "reservado"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(vehicle.situacao, Veiculo.Situacao.DISPONIVEL)

    def test_vehicle_sensitive_fields_follow_permissions_in_admin(self):
        model_admin = admin.site._registry[Veiculo]
        request = RequestFactory().get("/admin/estoque/veiculo/")
        request.user = self.user

        readonly = model_admin.get_readonly_fields(request)
        self.assertIn("situacao", readonly)
        self.assertIn("preco_anunciado", readonly)

        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="estoque",
                codename="change_vehicle_status",
            ),
            Permission.objects.get(
                content_type__app_label="estoque",
                codename="change_vehicle_price",
            ),
        )
        request.user = get_user_model().objects.get(pk=self.user.pk)
        readonly = model_admin.get_readonly_fields(request)
        self.assertNotIn("situacao", readonly)
        self.assertNotIn("preco_anunciado", readonly)

    def test_vehicle_creation_is_audited(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="Civic")
        response = self.client.post(
            "/api/v1/veiculos/",
            {
                "placa": "ABC1234",
                "modelo": model.pk,
                "versao": "Touring",
                "chassi": "9BWZZZ377VT0024AB",
                "renavam": "00000001234",
                "ano_fabricacao": 2024,
                "ano_modelo": 2025,
                "cor": "preta",
                "combustivel": "flex",
                "cambio": "automatico",
                "quilometragem": 1000,
                "data_entrada": "2026-12-14",
                "valor_entrada": "100000.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        entry = RegistroAuditoria.objects.get(
            entidade="estoque.Veiculo",
            identificador=str(response.data["id"]),
            acao=RegistroAuditoria.Acao.CRIACAO,
        )
        self.assertEqual(entry.responsavel, self.user)
        self.assertNotIn("password", str(entry.alteracoes))

    def test_successful_update_is_audited(self):
        vehicle = self.create_vehicle()
        response = self.client.patch(
            f"/api/v1/veiculos/{vehicle.pk}/",
            {"observacoes": "Revisão concluída"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        entry = RegistroAuditoria.objects.get(
            entidade="estoque.Veiculo",
            identificador=str(vehicle.pk),
            acao=RegistroAuditoria.Acao.ALTERACAO,
        )
        self.assertEqual(entry.responsavel, self.user)
        self.assertIn("observacoes", entry.alteracoes)
        self.assertEqual(
            entry.alteracoes["observacoes"]["after"],
            "Revisão concluída",
        )

    def test_invalid_payload_uses_problem_details(self):
        response = self.client.post(
            "/api/v1/marcas/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response["Content-Type"].split(";")[0],
            "application/problem+json",
        )
        self.assertIn("errors", response.data)
