from django.http import HttpResponseNotImplemented


def estoque_atual(request):
    return HttpResponseNotImplemented(
        "O relatório de estoque atual ainda não foi implementado."
    )


def estoque_geral(request):
    return HttpResponseNotImplemented(
        "O relatório geral de veículos ainda não foi implementado."
    )