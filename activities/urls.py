from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("ishlar/", views.activity_list, name="activity_list"),
    path("ishlar/yangi/", views.activity_create, name="activity_create"),
    path("ishlar/tahlil/", views.activity_extract, name="activity_extract"),
    path("ishlar/<int:pk>/", views.activity_detail, name="activity_detail"),
    path("ishlar/<int:pk>/tahrirlash/", views.activity_edit, name="activity_edit"),
    path("ishlar/<int:pk>/ochirish/", views.activity_delete, name="activity_delete"),
    path("ishlar/<int:pk>/fayl/", views.activity_file, name="activity_file"),
    path("tasdiqlash/", views.review_queue, name="review_queue"),
    path("tasdiqlash/ommaviy/", views.review_bulk, name="review_bulk"),
    path("audit/", views.audit_log, name="audit_log"),
    path("oqituvchilar/", views.teacher_list, name="teacher_list"),
    path("oqituvchilar/<int:pk>/", views.teacher_detail, name="teacher_detail"),
    path("oqituvchilar/<int:pk>/excel/", views.teacher_export, name="teacher_export"),
    path("oqituvchilar/<int:pk>/pdf/", views.teacher_pdf, name="teacher_pdf"),
    path("oqituvchilar/<int:pk>/reja/", views.plan_individual, name="plan_individual"),
    path("hisobot/", views.report, name="report"),
    path("hisobot/excel/", views.report_export, name="report_export"),
    path("hisobot/pdf/", views.report_pdf, name="report_pdf"),
    path("reja/", views.plan, name="plan"),
    path("reja/tahrirlash/", views.plan_edit, name="plan_edit"),
    path("reja/import/", views.plan_import, name="plan_import"),
]
