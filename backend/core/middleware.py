from django.contrib.auth import get_user
from django.contrib.auth.middleware import AuthenticationMiddleware
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.utils.functional import SimpleLazyObject


class LegacySessionAuthenticationMiddleware(AuthenticationMiddleware):
    def process_request(self, request):
        request.user = SimpleLazyObject(lambda: self.get_user(request))

    @staticmethod
    def get_user(request):
        try:
            return get_user(request)
        except ValidationError:
            request.session.flush()
            request._cached_user = AnonymousUser()
            return request._cached_user
