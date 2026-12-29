import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import Client, TestCase
from rest_framework.test import APIClient

from auditoria.models import RegistroAuditoria


class SessionAuthenticationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="ana.silva",
            full_name="Ana Silva",
            password="Secure-test-password-2026",
        )
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="estoque",
                codename="view_veiculo",
            )
        )
        self.client = APIClient(enforce_csrf_checks=True)

    def test_default_groups_are_created_with_expected_permissions(self):
        admin_group = Group.objects.get(name="ADMINISTRADOR")
        employee_group = Group.objects.get(name="FUNCIONÁRIO")

        self.assertTrue(
            admin_group.permissions.filter(
                content_type__app_label="auth",
                codename="add_group",
            ).exists()
        )
        self.assertTrue(
            admin_group.permissions.filter(
                codename="change_stock_entry_status"
            ).exists()
        )
        self.assertTrue(
            employee_group.permissions.filter(codename="view_veiculo").exists()
        )
        self.assertTrue(
            employee_group.permissions.filter(
                content_type__app_label="clientes",
                codename="add_cliente",
            ).exists()
        )
        self.assertTrue(
            employee_group.permissions.filter(
                content_type__app_label="clientes",
                codename="add_interacaocliente",
            ).exists()
        )
        self.assertTrue(
            employee_group.permissions.filter(
                content_type__app_label="clientes",
                codename="view_perfilrelacionamento",
            ).exists()
        )
        self.assertFalse(
            employee_group.permissions.filter(
                content_type__app_label="clientes",
                codename="change_perfilrelacionamento",
            ).exists()
        )
        self.assertFalse(
            employee_group.permissions.filter(
                content_type__app_label="clientes",
                codename="delete_cliente",
            ).exists()
        )
        self.assertFalse(
            employee_group.permissions.filter(
                codename="change_stock_entry_status"
            ).exists()
        )

    def test_session_login_requires_csrf_and_authenticates(self):
        csrf = self.client.get("/api/v1/auth/csrf/")
        self.assertEqual(csrf.status_code, 200)
        token = csrf.json()["csrfToken"]

        rejected = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps(
                {
                    "username": "ana.silva",
                    "password": "Secure-test-password-2026",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(rejected.status_code, 403)
        self.assertEqual(
            rejected["Content-Type"].split(";")[0],
            "application/problem+json",
        )

        accepted = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps(
                {
                    "username": "ana.silva",
                    "password": "Secure-test-password-2026",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.json()["full_name"], "Ana Silva")
        self.assertEqual(accepted.json()["id"], str(self.user.pk))
        self.assertTrue(accepted.json()["csrfToken"])

        listing = self.client.get("/api/v1/veiculos/")
        self.assertEqual(listing.status_code, 200)

        logout = self.client.post(
            "/api/v1/auth/logout/",
            data="{}",
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/veiculos/").status_code, 403)

    def test_invalid_credentials_use_problem_details(self):
        token = self.client.get("/api/v1/auth/csrf/").json()["csrfToken"]
        response = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps({"username": "ana.silva", "password": "wrong"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], 400)

    def test_admin_user_creation_is_audited_without_password(self):
        admin_user = get_user_model().objects.create_superuser(
            username="admin",
            full_name="Administrador",
            password="Secure-admin-password-2026",
        )
        client = Client()
        client.force_login(admin_user)

        response = client.post(
            "/admin/accounts/user/add/",
            {
                "username": "novo.funcionario",
                "full_name": "Novo Funcionário",
                "email": "",
                "password1": "Secure-new-user-password-2026",
                "password2": "Secure-new-user-password-2026",
                "is_active": "on",
                "is_staff": "on",
            },
        )
        self.assertEqual(response.status_code, 302)

        new_user = get_user_model().objects.get(username="novo.funcionario")
        entry = RegistroAuditoria.objects.get(
            entidade="accounts.User",
            identificador=str(new_user.pk),
            acao=RegistroAuditoria.Acao.CRIACAO,
        )
        self.assertEqual(entry.responsavel, admin_user)
        self.assertNotIn("password", str(entry.alteracoes))
