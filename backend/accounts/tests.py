import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import Client, TestCase
from rest_framework.test import APIClient

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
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

    def test_api_login_locks_only_the_failed_username_and_ip(self):
        token = self.client.get("/api/v1/auth/csrf/").json()["csrfToken"]

        for _ in range(5):
            response = self.client.post(
                "/api/v1/auth/session/",
                data=json.dumps(
                    {"username": "ana.silva", "password": "wrong"}
                ),
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            )

        self.assertEqual(response.status_code, 429)
        attempt = AccessAttempt.objects.get(
            username="ana.silva",
            ip_address="127.0.0.1",
        )
        self.assertEqual(attempt.failures_since_start, 5)
        self.assertEqual(
            AccessFailureLog.objects.filter(username="ana.silva").count(),
            5,
        )
        self.assertNotIn("ana.silva", response.content.decode())

        locked_retry = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps(
                {"username": "ana.silva", "password": "another-wrong-password"}
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(locked_retry.status_code, 429)
        attempt.refresh_from_db()
        self.assertEqual(attempt.failures_since_start, 5)
        self.assertEqual(
            AccessFailureLog.objects.filter(username="ana.silva").count(),
            5,
        )

        other_user = get_user_model().objects.create_user(
            username="bruno.silva",
            full_name="Bruno Silva",
            password="Secure-test-password-2026",
        )
        other_login = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps(
                {
                    "username": other_user.username,
                    "password": "Secure-test-password-2026",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(other_login.status_code, 200)

        self.client.post(
            "/api/v1/auth/logout/",
            data="{}",
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )
        another_ip_login = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps(
                {
                    "username": self.user.username,
                    "password": "Secure-test-password-2026",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
            REMOTE_ADDR="192.0.2.10",
        )
        self.assertEqual(another_ip_login.status_code, 200)

    def test_successful_api_login_resets_failures_and_records_access(self):
        token = self.client.get("/api/v1/auth/csrf/").json()["csrfToken"]
        for _ in range(2):
            self.client.post(
                "/api/v1/auth/session/",
                data=json.dumps(
                    {"username": self.user.username, "password": "wrong"}
                ),
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            )

        accepted = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps(
                {
                    "username": self.user.username,
                    "password": "Secure-test-password-2026",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(accepted.status_code, 200)
        self.assertFalse(
            AccessAttempt.objects.filter(username=self.user.username).exists()
        )
        access_log = AccessLog.objects.get(username=self.user.username)
        self.client.post(
            "/api/v1/auth/logout/",
            data="{}",
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )
        access_log.refresh_from_db()
        self.assertIsNotNone(access_log.logout_time)

    def test_admin_login_records_failed_and_successful_access(self):
        admin_user = get_user_model().objects.create_superuser(
            username="admin.login",
            full_name="Admin Login",
            password="Secure-admin-password-2026",
        )
        client = Client()

        failed = client.post(
            "/admin/login/",
            {"username": admin_user.username, "password": "wrong"},
        )
        self.assertEqual(failed.status_code, 200)
        self.assertTrue(
            AccessFailureLog.objects.filter(username=admin_user.username).exists()
        )

        accepted = client.post(
            "/admin/login/",
            {
                "username": admin_user.username,
                "password": "Secure-admin-password-2026",
                "next": "/admin/",
            },
        )
        self.assertEqual(accepted.status_code, 302)
        self.assertTrue(
            AccessLog.objects.filter(username=admin_user.username).exists()
        )
        logout = client.post("/admin/logout/")
        self.assertEqual(logout.status_code, 200)
        self.assertIsNotNone(
            AccessLog.objects.get(username=admin_user.username).logout_time
        )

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
