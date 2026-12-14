from django.test import TestCase


class HomeRouteTests(TestCase):
    def test_root_redirects_to_admin(self):
        response = self.client.get("/")

        self.assertRedirects(
            response,
            "/admin/",
            fetch_redirect_response=False,
        )

    def test_legacy_integer_user_session_is_flushed_and_redirects_to_login(self):
        session = self.client.session
        session["_auth_user_id"] = "1"
        session["_auth_user_backend"] = (
            "django.contrib.auth.backends.ModelBackend"
        )
        session["_auth_user_hash"] = "legacy-session-hash"
        session.save()

        response = self.client.get("/admin/")

        self.assertRedirects(
            response,
            "/admin/login/?next=/admin/",
            fetch_redirect_response=False,
        )
        self.assertNotIn("_auth_user_id", self.client.session)
