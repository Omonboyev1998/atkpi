from django.urls import path

from . import views

urlpatterns = [
    path("profil/", views.profile, name="profile"),
    path("profil/tahrirlash/", views.profile_edit, name="profile_edit"),
    path("foydalanuvchilar/<int:pk>/rasm/", views.user_photo, name="user_photo"),
    path("foydalanuvchilar/", views.user_list, name="user_list"),
    path("foydalanuvchilar/yangi/", views.user_create, name="user_create"),
    path("foydalanuvchilar/<int:pk>/", views.user_edit, name="user_edit"),
    path("foydalanuvchilar/<int:pk>/parol/", views.user_set_password, name="user_set_password"),
]
