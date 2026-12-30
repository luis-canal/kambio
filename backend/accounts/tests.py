import json
from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import Client, RequestFactory, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from auditoria.models import RegistroAuditoria
from .models import RegistroDesbloqueioAcesso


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
        self.assertTrue(
            employee_group.permissions.filter(
                content_type__app_label="financeiro",
                codename="add_titulofinanceiro",
            ).exists()
        )
        self.assertTrue(
            employee_group.permissions.filter(
                content_type__app_label="financeiro",
                codename="view_analise_financeira",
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
        unknown_user_response = self.client.post(
            "/api/v1/auth/session/",
            data=json.dumps(
                {"username": "usuario.inexistente", "password": "wrong"}
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], 400)
        self.assertEqual(response.json(), unknown_user_response.json())
        self.assertEqual(response.json()["detail"], "Credenciais inválidas.")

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
        ultimo_erro = attempt.attempt_time
        self.assertEqual(
            AccessFailureLog.objects.filter(username="ana.silva").count(),
            5,
        )
        self.assertNotIn("ana.silva", response.content.decode())
        self.assertEqual(
            response.content.decode(),
            "Acesso temporariamente bloqueado. Tente novamente mais tarde.",
        )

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
        self.assertEqual(attempt.attempt_time, ultimo_erro)
        self.assertEqual(
            AccessFailureLog.objects.filter(username="ana.silva").count(),
            5,
        )

        unknown_user_response = None
        for _ in range(5):
            unknown_user_response = self.client.post(
                "/api/v1/auth/session/",
                data=json.dumps(
                    {
                        "username": "usuario.inexistente",
                        "password": "wrong",
                    }
                ),
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            )
        self.assertEqual(unknown_user_response.status_code, 429)
        self.assertEqual(unknown_user_response.content, response.content)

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

    def test_lockout_expires_after_two_hours(self):
        tentativa_expirada = AccessAttempt.objects.create(
            username=self.user.username,
            ip_address="127.0.0.1",
            user_agent="Teste",
            http_accept="*/*",
            path_info="/api/v1/auth/session/",
            get_data="",
            post_data="",
            failures_since_start=5,
        )
        AccessAttempt.objects.filter(pk=tentativa_expirada.pk).update(
            attempt_time=timezone.now() - timedelta(hours=2, seconds=1)
        )
        token = self.client.get("/api/v1/auth/csrf/").json()["csrfToken"]

        response = self.client.post(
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

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            AccessAttempt.objects.filter(username=self.user.username).exists()
        )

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


class AccessSecurityAdminTests(TestCase):
    def setUp(self):
        self.admin_user = get_user_model().objects.create_superuser(
            username="admin.seguranca",
            full_name="Admin Segurança",
            password="Secure-admin-password-2026",
        )
        self.client = Client()
        self.client.force_login(self.admin_user)

    def test_unlock_action_clears_the_user_ip_pair_and_keeps_audit(self):
        primeira_tentativa = AccessAttempt.objects.create(
            username="usuario.bloqueado",
            ip_address="192.0.2.1",
            user_agent="Navegador A",
            http_accept="*/*",
            path_info="/api/v1/auth/session/",
            get_data="",
            post_data="",
            failures_since_start=5,
        )
        AccessAttempt.objects.create(
            username="usuario.bloqueado",
            ip_address="192.0.2.1",
            user_agent="Navegador B",
            http_accept="*/*",
            path_info="/admin/login/",
            get_data="",
            post_data="",
            failures_since_start=2,
        )
        AccessAttempt.objects.create(
            username="usuario.bloqueado",
            ip_address="192.0.2.2",
            user_agent="Navegador A",
            http_accept="*/*",
            path_info="/api/v1/auth/session/",
            get_data="",
            post_data="",
            failures_since_start=1,
        )

        response = self.client.post(
            "/admin/axes/accessattempt/",
            {
                "action": "desbloquear_combinacoes_selecionadas",
                "_selected_action": [str(primeira_tentativa.pk)],
                "index": "0",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            AccessAttempt.objects.filter(
                username="usuario.bloqueado",
                ip_address="192.0.2.1",
            ).exists()
        )
        self.assertTrue(
            AccessAttempt.objects.filter(
                username="usuario.bloqueado",
                ip_address="192.0.2.2",
            ).exists()
        )
        registro = RegistroDesbloqueioAcesso.objects.get()
        self.assertEqual(registro.administrador, self.admin_user)
        self.assertEqual(registro.administrador_username, "admin.seguranca")
        self.assertEqual(registro.usuario_username, "usuario.bloqueado")
        self.assertEqual(registro.ip_address, "192.0.2.1")
        self.assertEqual(registro.tentativas_removidas, 2)

    def test_access_security_models_are_grouped_and_unlock_audit_is_read_only(self):
        request = RequestFactory().get("/admin/")
        request.user = self.admin_user

        app_list = admin.site.get_app_list(request)
        security_app = next(app for app in app_list if app["app_label"] == "axes")
        account_app = next(app for app in app_list if app["app_label"] == "accounts")
        security_model_names = {
            model["object_name"] for model in security_app["models"]
        }
        account_model_names = {
            model["object_name"] for model in account_app["models"]
        }

        self.assertEqual(security_app["name"], "Acessos e Segurança")
        self.assertIn("AccessAttempt", security_model_names)
        self.assertIn("AccessFailureLog", security_model_names)
        self.assertIn("AccessLog", security_model_names)
        self.assertIn("RegistroDesbloqueioAcesso", security_model_names)
        self.assertNotIn("RegistroDesbloqueioAcesso", account_model_names)

        security_app_index = admin.site.get_app_list(request, app_label="axes")
        security_app_model_names = {
            model["object_name"]
            for model in security_app_index[0]["models"]
        }
        self.assertIn("RegistroDesbloqueioAcesso", security_app_model_names)
        self.assertEqual(self.client.get("/admin/axes/").status_code, 200)

        for path in (
            "/admin/axes/accessattempt/",
            "/admin/axes/accessfailurelog/",
            "/admin/axes/accesslog/",
            "/admin/accounts/registrodesbloqueioacesso/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

        registro_admin = admin.site._registry[RegistroDesbloqueioAcesso]
        self.assertFalse(registro_admin.has_add_permission(request))
        self.assertFalse(registro_admin.has_change_permission(request))
        self.assertFalse(registro_admin.has_delete_permission(request))
