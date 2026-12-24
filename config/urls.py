from django.contrib import admin
from django.contrib.auth import views as auth_views
from accounts.forms import LoginForm
from django.urls import include, path, reverse_lazy

admin.site.site_header = "Kafedra faoliyati — boshqaruv"
admin.site.site_title = "Kafedra faoliyati"
admin.site.index_title = "Ma'lumotlar"

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "login/",
        auth_views.LoginView.as_view(redirect_authenticated_user=True, authentication_form=LoginForm),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "parol/",
        auth_views.PasswordChangeView.as_view(success_url=reverse_lazy("password_change_done")),
        name="password_change",
    ),
    path(
        "parol/ok/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    path("", include("activities.urls")),
    path("", include("accounts.urls")),
]
