from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    AcademicTitleRecord, EducationRecord, IdentityDocument, LanguageCertificate, QualificationCourse, User,
)


@admin.register(EducationRecord)
class EducationRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "level", "institution", "date")
    list_filter = ("level",)
    search_fields = ("user__last_name", "institution")


@admin.register(AcademicTitleRecord)
class AcademicTitleRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "issued_by", "date")


@admin.register(QualificationCourse)
class QualificationCourseAdmin(admin.ModelAdmin):
    list_display = ("user", "name", "organization", "start_date", "end_date", "hours")
    search_fields = ("user__last_name", "name")


@admin.register(LanguageCertificate)
class LanguageCertificateAdmin(admin.ModelAdmin):
    list_display = ("user", "language", "certificate", "level", "issue_date", "expiry_date")
    list_filter = ("language",)


@admin.register(IdentityDocument)
class IdentityDocumentAdmin(admin.ModelAdmin):
    list_display = ("user", "doc_type", "issue_date", "expiry_date")


@admin.register(User)
class KafedraUserAdmin(UserAdmin):
    list_display = ("username", "full_name", "role", "position", "academic_degree", "is_active")
    list_filter = ("role", "position", "academic_degree", "is_active")
    search_fields = ("username", "last_name", "first_name", "middle_name")
    fieldsets = UserAdmin.fieldsets + (
        ("Kafedra", {"fields": ("role", "middle_name", "position", "employment_type", "rate", "hire_date",
                                "pedagogical_experience", "academic_degree", "academic_title", "science_field")}),
        ("Shaxsiy", {"fields": ("birth_date", "gender", "phone", "photo", "education_institution",
                                "graduation_year", "specialty", "bio")}),
        ("Ilmiy profil", {"fields": ("orcid", "scopus_id", "google_scholar", "h_index", "scopus_citations")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Kafedra", {"fields": ("role", "last_name", "first_name", "middle_name", "position")}),
    )


from .models import Objektivka  # noqa: E402


@admin.register(Objektivka)
class ObjektivkaAdmin(admin.ModelAdmin):
    list_display = ("user", "nationality", "birth_place", "updated_at")
    search_fields = ("user__last_name", "user__first_name")
