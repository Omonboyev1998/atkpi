"""Tizim ichidagi bildirishnomalar (qo'ng'iroqcha) va Telegram'ga bir vaqtda yuborish."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts import telegram

from .models import Notification


def push(users, text, url="", kind=Notification.Kind.INFO, sender=None, telegram_too=True, absolute_url=""):
    """Foydalanuvchilarga bildirishnoma yaratadi; Telegram ulanganlarga xabar ham yuboradi."""
    users = [u for u in {u.pk: u for u in users if u is not None}.values()]
    Notification.objects.bulk_create([
        Notification(user=u, sender=sender, kind=kind, text=text[:2000], url=url[:300]) for u in users
    ])
    if telegram_too:
        tg_text = telegram.escape(text) + (f"\n\n{absolute_url}" if absolute_url else "")
        telegram.notify(users, tg_text)
    return len(users)


def notify_reviewed(activity, url):
    """Ish ko'rib chiqildi — tizim ichida (Telegram'ni telegram.notify_reviewed yuboradi)."""
    from django.urls import reverse

    text, kind = {
        "approved": (f"Ishingiz tasdiqlandi: «{activity.title}»", Notification.Kind.SUCCESS),
        "revision": (f"Ishingiz tuzatishga qaytarildi: «{activity.title}». Izoh: {activity.review_comment}",
                     Notification.Kind.WARNING),
        "rejected": (f"Ishingiz rad etildi: «{activity.title}». Izoh: {activity.review_comment}",
                     Notification.Kind.ERROR),
    }.get(activity.status, (f"Ishingiz ko'rib chiqildi: «{activity.title}»", Notification.Kind.INFO))
    push([activity.user, *activity.co_users.all()], text, reverse("activity_detail", args=[activity.pk]), kind,
         sender=activity.reviewed_by, telegram_too=False)


def notify_new_activity(activity, resubmitted=False):
    from django.urls import reverse

    head = "Qayta yuborilgan ish" if resubmitted else "Yangi ish tasdiqlash uchun"
    push(telegram.reviewers_for(activity), f"{head}: {activity.user.short_name} — «{activity.title}»",
         reverse("activity_detail", args=[activity.pk]), Notification.Kind.INFO, sender=activity.user,
         telegram_too=False)


# --------------------------------------------------------------------------- view'lar

@login_required
def notification_list(request):
    qs = request.user.notifications.select_related("sender")
    only_unread = request.GET.get("unread") == "1"
    if only_unread:
        qs = qs.filter(read_at__isnull=True)
    return render(request, "activities/notifications.html", {"items": qs[:100], "only_unread": only_unread})


@login_required
def notification_open(request, pk):
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if not n.read_at:
        n.read_at = timezone.now()
        n.save(update_fields=["read_at"])
    if n.url and url_has_allowed_host_and_scheme(n.url, allowed_hosts={request.get_host()}):
        return redirect(n.url)
    return redirect("notifications")


@login_required
@require_POST
def notification_read_all(request):
    n = request.user.notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
    messages.success(request, f"{n} ta bildirishnoma o'qilgan deb belgilandi.")
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect("notifications")
