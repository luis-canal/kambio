"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path(
        '',
        RedirectView.as_view(pattern_name='admin:index', permanent=False),
        name='home',
    ),
    path('admin/', admin.site.urls),
    path('relatorios/', include('relatorios.urls')),
    path('api/v1/', include('accounts.urls')),
    path('api/v1/', include('clientes.api.urls')),
    path('api/v1/', include('estoque.api.urls')),
    path('api/v1/financeiro/', include('financeiro.api.urls')),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
