"""Ishni ko'rib chiqish qarorlarini qo'llash (bitta va ommaviy tasdiqlash uchun umumiy)."""
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts import telegram

from .models import ActivityLog, Status

DECISIONS = {
    "approve": (Status.APPROVED, ActivityLog.Action.APPROVED, "Ish tasdiqlandi."),
    "revision": (Status.REVISION, ActivityLog.Action.REVISION, "Ish tuzatishga qaytarildi."),
    "reject": (Status.REJECTED, ActivityLog.Action.REJECTED, "Ish rad etildi."),
}


def apply_review(request, activity, decision, comment="", quantity=None, checked=None, bulk=False):
    status, action, message = DECISIONS[decision]
    with transaction.atomic():
        if decision == "approve" and quantity is not None and quantity != activity.quantity:
            ActivityLog.record(activity, request.user, ActivityLog.Action.QUANTITY,
                               f"{activity.quantity.normalize():f} → {quantity.normalize():f}",
                               old=str(activity.quantity), new=str(quantity))
            activity.quantity = quantity
        activity.status = status
        activity.review_comment = comment
        activity.review_checklist = list(checked or [])
        activity.reviewed_by = request.user
        activity.reviewed_at = timezone.now()
        activity.save(update_fields=["status", "review_comment", "review_checklist", "reviewed_by", "reviewed_at",
                                     "quantity", "updated_at"])
        ActivityLog.record(activity, request.user, action, comment,
                           checklist=activity.review_checklist, bulk=bulk)
        from .tasks import sync_from_activity

        sync_from_activity(activity)
        url = request.build_absolute_uri(reverse("activity_detail", args=[activity.pk]))
        telegram.notify_reviewed(activity, url)
        notify_in_app_reviewed(activity, url)
    return message


def notify_in_app_reviewed(activity, url):
    """Tizim ichidagi bildirishnoma (B bosqichida to'ldiriladi)."""
    try:
        from .notify import notify_reviewed
    except ImportError:
        return
    notify_reviewed(activity, url)


def pending_for(user):
    """Foydalanuvchi ko'rib chiqishi kerak bo'lgan kutilayotgan ishlar."""
    from .models import Activity, Status

    qs = Activity.objects.filter(status=Status.PENDING).select_related("user", "category", "year")
    groups = user.review_groups
    if groups is not None:
        qs = qs.filter(category__group__in=groups)
    if not user.is_admin_role:
        qs = qs.exclude(user=user).exclude(co_users=user)
    return qs.order_by("created_at").distinct()
