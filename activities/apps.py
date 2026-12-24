from django.apps import AppConfig


def _remind_on_login(sender, request, user, **kwargs):
    # Kirgandan keyingi birinchi sahifada «Qolgan ishlar» oynasi chiqadi
    if getattr(user, "is_teacher", False):
        request.session["debt_reminder"] = True


class ActivitiesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "activities"
    verbose_name = "Faoliyat va rejalar"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in

        user_logged_in.connect(_remind_on_login, dispatch_uid="activities_debt_reminder")
