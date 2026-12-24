from django.urls import path

from . import documents, objektivka, registration, scholar, telegram, views

urlpatterns = [
    path("profil/", views.profile, name="profile"),
    path("profil/tahrirlash/", views.profile_edit, name="profile_edit"),
    path("profil/hujjatlar/", documents.documents, name="my_documents"),
    path("profil/malumotnoma/", objektivka.objektivka_edit, name="objektivka"),
    path("profil/malumotnoma/yuklab-olish/", objektivka.objektivka_download, name="objektivka_download"),
    path("foydalanuvchilar/<int:uid>/malumotnoma/", objektivka.objektivka_edit, name="objektivka_of"),
    path("foydalanuvchilar/<int:uid>/malumotnoma/yuklab-olish/", objektivka.objektivka_download,
         name="objektivka_download_of"),
    path("profil/orcid/", scholar.orcid_view, name="orcid_works"),
    path("profil/scopus/yangilash/", scholar.scopus_refresh, name="scopus_refresh"),
    path("profil/telegram/ulash/", telegram.connect, name="telegram_connect"),
    path("profil/telegram/uzish/", telegram.disconnect, name="telegram_disconnect"),
    path("telegram/webhook/<str:secret>/", telegram.webhook, name="telegram_webhook"),
    path("foydalanuvchilar/<int:pk>/rasm/", views.user_photo, name="user_photo"),
    path("royxatdan-otish/", registration.register, name="register"),
    path("royxatdan-otish/yuborildi/", registration.register_done, name="register_done"),
    path("foydalanuvchilar/<int:pk>/tasdiqlash/", registration.approve, name="user_approve"),
    path("foydalanuvchilar/<int:pk>/rad-etish/", registration.reject, name="user_reject"),
    path("foydalanuvchilar/", views.user_list, name="user_list"),
    path("foydalanuvchilar/yangi/", views.user_create, name="user_create"),
    path("foydalanuvchilar/import/", views.user_import, name="user_import"),
    path("foydalanuvchilar/import/shablon/", views.user_import_template, name="user_import_template"),
    path("foydalanuvchilar/<int:pk>/", views.user_edit, name="user_edit"),
    path("foydalanuvchilar/<int:pk>/parol/", views.user_set_password, name="user_set_password"),
    # Shaxsiy hujjatlar
    path("foydalanuvchilar/<int:uid>/hujjatlar/", documents.documents, name="documents_of"),
    path("foydalanuvchilar/<int:uid>/hujjatlar/shaxs/", documents.identity_edit, name="identity_edit"),
    path("foydalanuvchilar/<int:uid>/hujjatlar/shaxs/ochirish/", documents.identity_delete, name="identity_delete"),
    path("foydalanuvchilar/<int:uid>/hujjatlar/<slug:kind>/yangi/", documents.doc_edit, name="doc_create"),
    path("foydalanuvchilar/<int:uid>/hujjatlar/<slug:kind>/<int:pk>/", documents.doc_edit, name="doc_edit"),
    path("foydalanuvchilar/<int:uid>/hujjatlar/<slug:kind>/<int:pk>/ochirish/", documents.doc_delete, name="doc_delete"),
    path("hujjat/<slug:kind>/<int:pk>/fayl/", documents.doc_file, name="doc_file"),
]
