from django.contrib.admin.apps import AdminConfig
from django.contrib.admin.sites import AdminSite


class KambioAdminConfig(AdminConfig):
    default_site = "core.admin.KambioAdminSite"


class KambioAdminSite(AdminSite):
    def get_app_list(self, request, app_label=None):
        app_list = super().get_app_list(request, app_label)
        if app_label not in (None, "accounts", "axes"):
            return app_list

        full_app_list = (
            app_list
            if app_label is None
            else super().get_app_list(request)
        )
        accounts_app = next(
            (app for app in full_app_list if app["app_label"] == "accounts"),
            None,
        )
        if accounts_app is None:
            return app_list

        unlock_model = next(
            (
                model
                for model in accounts_app["models"]
                if model["object_name"] == "RegistroDesbloqueioAcesso"
            ),
            None,
        )
        if unlock_model is None:
            return app_list

        if app_label in (None, "accounts"):
            app = next(
                (item for item in app_list if item["app_label"] == "accounts"),
                None,
            )
            if app is not None:
                app["models"] = [
                    model
                    for model in app["models"]
                    if model["object_name"] != "RegistroDesbloqueioAcesso"
                ]

        if app_label in (None, "axes"):
            app = next(
                (item for item in app_list if item["app_label"] == "axes"),
                None,
            )
            if app is not None:
                app["models"].append(unlock_model)
                app["models"].sort(key=lambda model: model["name"])

        return [app for app in app_list if app["models"]]
