from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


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
