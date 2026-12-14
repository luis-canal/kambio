from django.urls import path

from . import views

urlpatterns = [
    path("auth/csrf/", views.csrf_token, name="csrf-token"),
    path("auth/session/", views.session_login, name="session-login"),
    path("auth/logout/", views.session_logout, name="session-logout"),
]
