from django.http import JsonResponse
from django.views.csrf import csrf_failure as django_csrf_failure


def problem_response(request, status, title, detail):
    response = JsonResponse(
        {
            "type": "about:blank",
            "title": title,
            "status": status,
            "detail": detail,
            "instance": request.path,
        },
        status=status,
    )
    response["Content-Type"] = "application/problem+json"
    return response


def csrf_failure(request, reason=""):
    if request.path.startswith("/api/"):
        return problem_response(
            request,
            403,
            "Forbidden",
            "Token CSRF ausente ou inválido.",
        )
    return django_csrf_failure(request, reason=reason)
