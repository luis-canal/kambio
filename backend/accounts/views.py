import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie

from core.views import problem_response


def _read_credentials(request):
    if request.content_type != "application/json":
        return None, None
    try:
        payload = json.loads(request.body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, None
    if not isinstance(payload, dict):
        return None, None
    return payload.get("username"), payload.get("password")


@never_cache
@ensure_csrf_cookie
def csrf_token(request):
    return JsonResponse({"csrfToken": get_token(request)})


@never_cache
def session_login(request):
    if request.method != "POST":
        response = problem_response(
            request, 405, "Method Not Allowed", "Use POST para iniciar sessão."
        )
        response["Allow"] = "POST"
        return response

    username, password = _read_credentials(request)
    if not isinstance(username, str) or not isinstance(password, str):
        return problem_response(
            request,
            400,
            "Bad Request",
            "Envie username e password em um corpo JSON.",
        )

    user = authenticate(request, username=username, password=password)
    if user is None:
        return problem_response(
            request, 400, "Bad Request", "Credenciais inválidas."
        )

    login(request, user)
    return JsonResponse(
        {
            "id": str(user.pk),
            "username": user.get_username(),
            "full_name": user.full_name,
            "groups": list(user.groups.values_list("name", flat=True)),
            "csrfToken": get_token(request),
        }
    )


def session_logout(request):
    if request.method != "POST":
        response = problem_response(
            request, 405, "Method Not Allowed", "Use POST para encerrar sessão."
        )
        response["Allow"] = "POST"
        return response
    if not request.user.is_authenticated:
        return problem_response(
            request, 403, "Forbidden", "É necessário iniciar sessão."
        )

    logout(request)
    return JsonResponse({"detail": "Sessão encerrada."})
