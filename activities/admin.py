from django.contrib import admin

from .models import AcademicYear, Activity, Category, IndividualNorm, PlanNorm


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_current")
    list_editable = ("is_current",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("code", "short_name", "group", "unit", "file_required", "is_active", "order")
    list_filter = ("group", "is_active")
    list_editable = ("order", "is_active", "file_required")
    search_fields = ("short_name", "name")


@admin.register(PlanNorm)
class PlanNormAdmin(admin.ModelAdmin):
    list_display = ("year", "position", "category", "value", "text")
    list_filter = ("year", "position", "category__group")


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "category", "year", "date", "quantity", "status")
    list_filter = ("status", "year", "category__group", "category")
    search_fields = ("title", "user__last_name", "user__first_name")
    raw_id_fields = ("user", "reviewed_by")
    date_hierarchy = "date"


@admin.register(IndividualNorm)
class IndividualNormAdmin(admin.ModelAdmin):
    list_display = ("year", "user", "category", "value", "comment", "set_by")
    list_filter = ("year",)
    raw_id_fields = ("user", "set_by")
