from http import HTTPStatus

from rest_framework.views import exception_handler


def problem_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    status_code = response.status_code
    try:
        title = HTTPStatus(status_code).phrase
    except ValueError:
        title = "Erro"

    original_data = response.data
    if isinstance(original_data, dict) and "detail" in original_data:
        detail = str(original_data["detail"])
    elif status_code == 400:
        detail = "A requisição contém dados inválidos."
    else:
        detail = title

    problem = {
        "type": "about:blank",
        "title": title,
        "status": status_code,
        "detail": detail,
    }

    request = context.get("request")
    if request is not None:
        problem["instance"] = request.path
    if status_code == 400:
        problem["errors"] = original_data

    response.data = problem
    response.content_type = "application/problem+json"
    return response
