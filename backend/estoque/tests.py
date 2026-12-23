from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from auditoria.models import RegistroAuditoria
from estoque.models import (
    EntradaEstoque,
    HistoricoQuilometragem,
    Marca,
    Modelo,
    MovimentacaoEstoque,
    Veiculo,
)
from estoque.services import (
    alterar_situacao_entrada,
    cancelar_reserva,
    criar_entrada,
    reservar_entrada,
)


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
                "add_modelo",
                "view_veiculo",
                "add_veiculo",
                "change_veiculo",
                "delete_veiculo",
                "view_entradaestoque",
                "add_entradaestoque",
                "change_entradaestoque",
                "view_movimentacaoestoque",
            ),
        )
        self.user.user_permissions.add(*permissions)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def create_vehicle(
        self,
        *,
        brand_name="Honda",
        plate="ABC1234",
        status=EntradaEstoque.Situacao.DISPONIVEL,
        advertised_price="110000.00",
        **kwargs,
    ):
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
        }
        values.update(kwargs)
        vehicle = Veiculo.objects.create(**values)
        EntradaEstoque.objects.create(
            veiculo=vehicle,
            data_entrada=timezone.localdate(),
            valor_aquisicao="100000.00",
            preco_anunciado=advertised_price,
            situacao=status,
            encerrada=status
            in (
                EntradaEstoque.Situacao.VENDIDO,
                EntradaEstoque.Situacao.RETIRADO,
            ),
        )
        return vehicle

    def current_entry(self, vehicle):
        return EntradaEstoque.objects.get(veiculo=vehicle, encerrada=False)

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

    def test_entry_price_requires_specific_permission(self):
        vehicle = self.create_vehicle()
        entry = self.current_entry(vehicle)
        response = self.client.patch(
            f"/api/v1/entradas-estoque/{entry.pk}/",
            {"preco_anunciado": "120000.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            RegistroAuditoria.objects.filter(
                entidade="estoque.EntradaEstoque",
                identificador=str(entry.pk),
            ).exists()
        )

    def test_api_entry_creation_records_initial_movement(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="CRF")
        vehicle = Veiculo.objects.create(
            modelo=model,
            tipo=Veiculo.Tipo.MOTOCICLETA,
            ano_fabricacao=2023,
            ano_modelo=2023,
        )

        response = self.client.post(
            "/api/v1/entradas-estoque/",
            {
                "veiculo": vehicle.pk,
                "data_entrada": timezone.localdate().isoformat(),
                "origem": "compra",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        entry = EntradaEstoque.objects.get(pk=response.data["id"])
        movement = MovimentacaoEstoque.objects.get(entrada=entry)
        self.assertEqual(entry.situacao, EntradaEstoque.Situacao.EM_PREPARACAO)
        self.assertIsNone(entry.valor_aquisicao)
        self.assertEqual(
            movement.situacao_nova, EntradaEstoque.Situacao.EM_PREPARACAO
        )
        self.assertEqual(movement.responsavel, self.user)

    def test_status_changes_require_specific_permission(self):
        vehicle = self.create_vehicle()
        entry = self.current_entry(vehicle)
        response = self.client.post(
            f"/api/v1/entradas-estoque/{entry.pk}/situacao/",
            {"situacao": "reservado"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        entry.refresh_from_db()
        self.assertEqual(entry.situacao, EntradaEstoque.Situacao.DISPONIVEL)

        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="estoque",
                codename="change_stock_entry_status",
            )
        )
        self.client.force_authenticate(
            get_user_model().objects.get(pk=self.user.pk)
        )
        allowed = self.client.post(
            f"/api/v1/entradas-estoque/{entry.pk}/situacao/",
            {"situacao": "reservado"},
            format="json",
        )
        self.assertEqual(allowed.status_code, 200, allowed.data)
        entry.refresh_from_db()
        self.assertEqual(entry.situacao, EntradaEstoque.Situacao.RESERVADO)

    def test_sensitive_entry_fields_are_read_only_in_admin(self):
        model_admin = admin.site._registry[EntradaEstoque]
        request = RequestFactory().get("/admin/estoque/entradaestoque/")
        request.user = self.user

        readonly = model_admin.get_readonly_fields(request)
        self.assertIn("situacao", readonly)
        self.assertIn("preco_anunciado", readonly)

        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="estoque",
                codename="change_stock_entry_price",
            )
        )
        request.user = get_user_model().objects.get(pk=self.user.pk)
        readonly = model_admin.get_readonly_fields(request)
        self.assertIn("situacao", readonly)
        self.assertNotIn("preco_anunciado", readonly)

    def test_vehicle_admin_records_and_protects_mileage_history(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="Civic")
        vehicle_admin = admin.site._registry[Veiculo]
        request = RequestFactory().post("/admin/estoque/veiculo/add/")
        request.user = self.user
        vehicle = Veiculo(modelo=model, quilometragem=1000)

        vehicle_admin.save_model(request, vehicle, form=None, change=False)
        vehicle.quilometragem = 1100
        vehicle_admin.save_model(request, vehicle, form=None, change=True)

        self.assertEqual(
            list(
                vehicle.historico_quilometragem.values_list(
                    "quilometragem", flat=True
                ).order_by("quilometragem")
            ),
            [1000, 1100],
        )
        form_class = vehicle_admin.get_form(request, vehicle)
        form = form_class(
            data={
                "tipo": vehicle.tipo,
                "placa": vehicle.placa,
                "modelo": model.pk,
                "versao": vehicle.versao,
                "chassi": vehicle.chassi,
                "renavam": vehicle.renavam,
                "ano_fabricacao": vehicle.ano_fabricacao,
                "ano_modelo": vehicle.ano_modelo,
                "cor": vehicle.cor,
                "combustivel": vehicle.combustivel,
                "cambio": vehicle.cambio,
                "quilometragem": 1050,
                "observacoes": vehicle.observacoes,
            },
            instance=vehicle,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("quilometragem", form.errors)
        self.assertIn(
            "A quilometragem não pode ser menor que a medição anterior.",
            form.errors["quilometragem"][0],
        )

        vehicle.quilometragem = 1050
        with self.assertRaises(ValidationError):
            vehicle_admin.save_model(request, vehicle, form=None, change=True)

    def test_vehicle_admin_delete_requires_permission_and_no_entry(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="Civic")
        vehicle = Veiculo.objects.create(modelo=model)
        vehicle_admin = admin.site._registry[Veiculo]
        request = RequestFactory().get("/admin/estoque/veiculo/")
        request.user = self.user

        self.assertFalse(vehicle_admin.has_delete_permission(request, vehicle))
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="estoque",
                codename="delete_vehicle_without_operations",
            )
        )
        request.user = get_user_model().objects.get(pk=self.user.pk)
        self.assertTrue(vehicle_admin.has_delete_permission(request, vehicle))

        linked_vehicle = self.create_vehicle(plate="XYZ1234")
        self.assertFalse(
            vehicle_admin.has_delete_permission(request, linked_vehicle)
        )

    def test_vehicle_creation_is_audited(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="Civic")
        response = self.client.post(
            "/api/v1/veiculos/",
            {
                "tipo": "automovel",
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
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data["codigo_interno"])
        entry = RegistroAuditoria.objects.get(
            entidade="estoque.Veiculo",
            identificador=str(response.data["id"]),
            acao=RegistroAuditoria.Acao.CRIACAO,
        )
        self.assertEqual(entry.responsavel, self.user)
        self.assertNotIn("password", str(entry.alteracoes))
        measurement = HistoricoQuilometragem.objects.get(
            veiculo_id=response.data["id"]
        )
        self.assertEqual(measurement.quilometragem, 1000)
        self.assertEqual(measurement.responsavel, self.user)

    def test_mileage_updates_are_historical_and_cannot_decrease(self):
        vehicle = self.create_vehicle()
        response = self.client.post(
            f"/api/v1/veiculos/{vehicle.pk}/quilometragem/",
            {"quilometragem": 1200, "motivo": "Revisão"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        vehicle.refresh_from_db()
        self.assertEqual(vehicle.quilometragem, 1200)
        audit = RegistroAuditoria.objects.get(
            entidade="estoque.Veiculo",
            identificador=str(vehicle.pk),
            acao=RegistroAuditoria.Acao.ALTERACAO,
        )
        self.assertEqual(
            audit.alteracoes["quilometragem"],
            {"before": 1000, "after": 1200},
        )
        self.assertEqual(
            list(
                vehicle.historico_quilometragem.values_list(
                    "quilometragem", flat=True
                ).order_by("quilometragem")
            ),
            [1000, 1200],
        )
        history_response = self.client.get(
            f"/api/v1/veiculos/{vehicle.pk}/quilometragem/"
        )
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(
            [item["quilometragem"] for item in history_response.data],
            [1200, 1000],
        )

        rejected = self.client.post(
            f"/api/v1/veiculos/{vehicle.pk}/quilometragem/",
            {"quilometragem": 1100},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        vehicle.refresh_from_db()
        self.assertEqual(vehicle.quilometragem, 1200)

        vehicle.quilometragem = 1100
        with self.assertRaises(ValidationError):
            vehicle.save(update_fields=("quilometragem",))
        vehicle.refresh_from_db()
        self.assertEqual(vehicle.quilometragem, 1200)

    def test_vehicle_delete_requires_specific_permission_and_no_operations(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="Civic")
        vehicle = Veiculo.objects.create(modelo=model)

        url = f"/api/v1/veiculos/{vehicle.pk}/"
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="estoque",
                codename="delete_vehicle_without_operations",
            )
        )
        self.client.force_authenticate(
            get_user_model().objects.get(pk=self.user.pk)
        )
        self.assertEqual(self.client.delete(url).status_code, 204)

        linked_vehicle = self.create_vehicle(plate="XYZ1234")
        linked_response = self.client.delete(
            f"/api/v1/veiculos/{linked_vehicle.pk}/"
        )
        self.assertEqual(linked_response.status_code, 403)

    def test_inactive_catalog_items_cannot_be_used_for_new_records(self):
        brand = Marca.objects.create(nome="Inativa", ativo=False)
        response = self.client.post(
            "/api/v1/modelos/",
            {"marca": brand.pk, "nome": "Modelo"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        active_brand = Marca.objects.create(nome="Ativa")
        inactive_model = Modelo.objects.create(
            marca=active_brand, nome="Inativo", ativo=False
        )
        vehicle_response = self.client.post(
            "/api/v1/veiculos/",
            {"modelo": inactive_model.pk},
            format="json",
        )
        self.assertEqual(vehicle_response.status_code, 400)

    def test_acquisition_cost_cannot_be_written_through_stock_api(self):
        vehicle = self.create_vehicle()
        response = self.client.post(
            "/api/v1/entradas-estoque/",
            {
                "veiculo": vehicle.pk,
                "data_entrada": timezone.localdate().isoformat(),
                "valor_aquisicao": "50000.00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_undocumented_vehicle_can_be_created_with_normalized_identifiers(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="CRF")
        payload = {
            "tipo": "motocicleta",
            "modelo": model.pk,
            "chassi": None,
            "renavam": "",
            "ano_fabricacao": None,
            "ano_modelo": None,
        }
        response = self.client.post(
            "/api/v1/veiculos/",
            {**payload, "placa": " abc 1234 "},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["placa"], "ABC1234")
        self.assertIsNone(response.data["chassi"])
        self.assertIsNone(response.data["renavam"])
        without_identifiers = self.client.post(
            "/api/v1/veiculos/",
            payload,
            format="json",
        )
        self.assertEqual(without_identifiers.status_code, 201)

    def test_present_identifier_remains_unique_after_normalization(self):
        self.create_vehicle()
        brand = Marca.objects.get(nome="Honda")
        model = Modelo.objects.get(marca=brand, nome="Civic")

        response = self.client.post(
            "/api/v1/veiculos/",
            {
                "placa": " abc 1234 ",
                "modelo": model.pk,
                "chassi": None,
                "renavam": None,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("placa", response.data["errors"])

    def test_invalid_identifier_and_inconsistent_year_are_rejected(self):
        brand = Marca.objects.create(nome="Honda")
        model = Modelo.objects.create(marca=brand, nome="Civic")
        response = self.client.post(
            "/api/v1/veiculos/",
            {
                "placa": "INVALIDA",
                "modelo": model.pk,
                "ano_fabricacao": 2025,
                "ano_modelo": 2024,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("placa", response.data["errors"])
        self.assertIn("ano_modelo", response.data["errors"])

    def test_status_transitions_are_recorded_and_terminal(self):
        vehicle = self.create_vehicle()
        entry = self.current_entry(vehicle)

        reservar_entrada(entry.pk, responsavel=self.user)
        cancelar_reserva(entry.pk, responsavel=self.user)
        closed = alterar_situacao_entrada(
            entry.pk,
            EntradaEstoque.Situacao.VENDIDO,
            responsavel=self.user,
            motivo="Venda concluída",
        )

        self.assertTrue(closed.encerrada)
        self.assertEqual(closed.situacao, EntradaEstoque.Situacao.VENDIDO)
        self.assertEqual(
            list(
                closed.movimentacoes.values_list(
                    "situacao_anterior", "situacao_nova", "responsavel_id"
                ).order_by("pk")
            ),
            [
                ("disponivel", "reservado", self.user.pk),
                ("reservado", "disponivel", self.user.pk),
                ("disponivel", "vendido", self.user.pk),
            ],
        )
        with self.assertRaises(ValidationError):
            alterar_situacao_entrada(
                entry.pk, EntradaEstoque.Situacao.DISPONIVEL
            )

    def test_return_creates_a_new_entry_without_overwriting_history(self):
        vehicle = self.create_vehicle()
        first_entry = self.current_entry(vehicle)
        alterar_situacao_entrada(
            first_entry.pk, EntradaEstoque.Situacao.VENDIDO
        )

        second_entry = criar_entrada(
            veiculo=vehicle,
            data_entrada=timezone.localdate(),
            valor_aquisicao="105000.00",
            origem=EntradaEstoque.Origem.DEVOLUCAO,
        )

        self.assertEqual(
            EntradaEstoque.objects.filter(veiculo=vehicle).count(), 2
        )
        first_entry.refresh_from_db()
        self.assertTrue(first_entry.encerrada)
        self.assertEqual(first_entry.situacao, EntradaEstoque.Situacao.VENDIDO)
        self.assertFalse(second_entry.encerrada)
        self.assertEqual(
            second_entry.origem, EntradaEstoque.Origem.DEVOLUCAO
        )
        self.assertEqual(
            MovimentacaoEstoque.objects.filter(entrada=second_entry).count(),
            1,
        )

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
