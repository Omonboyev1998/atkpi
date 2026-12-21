from django.contrib import admin

from .models import AcademicYear, Activity, ActivityLog, Category, Checkpoint, IndividualNorm, Notification, PeriodicReport, PlanNorm, Task, TaskAssignment, TeacherNote


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_current")
    list_editable = ("is_current",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("code", "short_name", "group", "unit", "points", "file_required", "is_active", "order")
    list_filter = ("group", "is_active")
    list_editable = ("order", "is_active", "file_required", "points")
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


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "activity_title", "owner")
    list_filter = ("action",)
    search_fields = ("activity_title", "comment")
    readonly_fields = [f.name for f in ActivityLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Checkpoint)
class CheckpointAdmin(admin.ModelAdmin):
    list_display = ("year", "title", "date", "target_percent")
    list_filter = ("year",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "kind", "text", "read_at")
    list_filter = ("kind",)
    raw_id_fields = ("user", "sender")


class TaskAssignmentInline(admin.TabularInline):
    model = TaskAssignment
    extra = 0
    raw_id_fields = ("user", "activity")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "year", "deadline", "category", "created_by")
    list_filter = ("year",)
    inlines = [TaskAssignmentInline]


@admin.register(PeriodicReport)
class PeriodicReportAdmin(admin.ModelAdmin):
    list_display = ("title", "start_date", "end_date", "created_by", "created_at")


@admin.register(TeacherNote)
class TeacherNoteAdmin(admin.ModelAdmin):
    list_display = ("teacher", "kind", "author", "visible_to_teacher", "created_at")
    list_filter = ("kind", "visible_to_teacher")


from .models import Delegation, ReviewerAssignment  # noqa: E402


@admin.register(ReviewerAssignment)
class ReviewerAssignmentAdmin(admin.ModelAdmin):
    list_display = ("user", "group", "created_at")
    list_filter = ("group",)


@admin.register(Delegation)
class DelegationAdmin(admin.ModelAdmin):
    list_display = ("deputy", "start_date", "end_date", "reason", "created_by")
