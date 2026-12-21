"""Telegram bildirishnomalari.

Sozlash (muhit o'zgaruvchilari):
  TELEGRAM_BOT_TOKEN     — @BotFather bergan token
  TELEGRAM_BOT_USERNAME  — bot nomi, @ belgisisiz (masalan: kafedra_atkpi_bot)
Webhook build vaqtida `python manage.py telegram_setup` bilan o'rnatiladi.

Foydalanuvchi profilidagi "Telegram'ni ulash" tugmasi botga t.me/<bot>?start=<token> havolasi
bilan o'tkazadi; bot /start <token> ni olgach chat_id ni foydalanuvchiga bog'laydi.
"""
import hashlib
import hmac
import json
import logging
import secrets
import threading
import urllib.error
import urllib.request
from html import escape as _html_escape

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseForbidden, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Role, User

log = logging.getLogger(__name__)


def escape(text):
    """Telegram HTML rejimi uchun: faqat <, > va & ekranlanadi (o'zbekcha apostrof saqlanadi)."""
    return _html_escape(str(text), quote=False)


# --------------------------------------------------------------------------- API

def enabled():
    return bool(getattr(settings, "TELEGRAM_BOT_TOKEN", ""))


def webhook_secret():
    configured = getattr(settings, "TELEGRAM_WEBHOOK_SECRET", "")
    if configured:
        return configured
    return hashlib.sha256(f"tg-webhook:{settings.SECRET_KEY}".encode()).hexdigest()[:40]


def api_call(method, **payload):
    """Telegram Bot API chaqiruvi. Xatoda None qaytaradi (sayt ishlashi to'xtamaydi)."""
    if not enabled():
        return None
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        log.warning("Telegram %s xatosi: %s", method, e)
        return None


def send_message(chat_id, text):
    return api_call("sendMessage", chat_id=chat_id, text=text, parse_mode="HTML", disable_web_page_preview=True)


def _send_async(chat_id, text):
    threading.Thread(target=send_message, args=(chat_id, text), daemon=True).start()


def notify(users, text):
    """Telegram ulagan foydalanuvchilarga xabar yuboradi (tranzaksiya yakunlangach, fon oqimida)."""
    if not enabled():
        return 0
    chat_ids = {u.telegram_chat_id for u in users if u and u.telegram_chat_id}
    for chat_id in chat_ids:
        transaction.on_commit(lambda c=chat_id: _send_async(c, text))
    return len(chat_ids)


# --------------------------------------------------------------------------- hodisalar

def reviewers_for(activity):
    """Ishni ko'rib chiqadiganlar: mudir(lar), vakolatli o'rinbosar va shu yo'nalish mas'ullari.
    Ularning hammasi ishtirokchi bo'lsa — administratorlar."""
    from django.db.models import Q
    from django.utils import timezone

    today = timezone.localdate()
    participants = {activity.user_id, *activity.co_users.values_list("pk", flat=True)}
    qs = User.objects.filter(is_active=True).filter(
        Q(role=Role.MUDIR)
        | Q(role=Role.PO, delegations__start_date__lte=today, delegations__end_date__gte=today)
        | Q(role=Role.PO, review_assignments__group=activity.category.group)
    ).distinct()
    people = [u for u in qs if u.pk not in participants]
    if people:
        return people
    return list(User.objects.filter(is_active=True, role=Role.ADMIN))


def notify_new_activity(activity, url, resubmitted=False):
    head = "🔁 Qayta yuborilgan ish" if resubmitted else "🆕 Yangi ish tasdiqlash uchun"
    text = (f"{head}\n<b>{escape(activity.user.full_name)}</b>\n"
            f"{escape(activity.category.short_name)}\n«{escape(activity.title)}»\n\n{url}")
    return notify(reviewers_for(activity), text)


def notify_reviewed(activity, url):
    head = {"approved": "✅ Ishingiz tasdiqlandi", "revision": "↩️ Ishingiz tuzatishga qaytarildi",
            "rejected": "❌ Ishingiz rad etildi"}.get(activity.status, "Ishingiz ko'rib chiqildi")
    text = f"{head}\n«{escape(activity.title)}»\n{escape(activity.category.short_name)}"
    if activity.review_comment:
        text += f"\n\n<i>Izoh:</i> {escape(activity.review_comment)}"
    text += f"\n\n{url}"
    return notify([activity.user, *activity.co_users.all()], text)


# --------------------------------------------------------------------------- view'lar

@login_required
@require_POST
def connect(request):
    if not enabled() or not settings.TELEGRAM_BOT_USERNAME:
        messages.error(request, "Telegram bot hali sozlanmagan. Administratorga murojaat qiling.")
        return redirect("profile_edit")
    token = secrets.token_urlsafe(18)
    request.user.telegram_link_token = token
    request.user.save(update_fields=["telegram_link_token"])
    return redirect(f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={token}")


@login_required
@require_POST
def disconnect(request):
    request.user.telegram_chat_id = ""
    request.user.telegram_link_token = ""
    request.user.save(update_fields=["telegram_chat_id", "telegram_link_token"])
    messages.success(request, "Telegram bildirishnomalari o'chirildi.")
    return redirect("profile_edit")


HELP = ("Bu bot kafedra faoliyati tizimidan bildirishnomalar yuboradi.\n"
        "Ulash uchun saytda: Profil → Telegram'ni ulash.\n/stop — bildirishnomalarni o'chirish.")


@csrf_exempt
def webhook(request, secret):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    expected = webhook_secret()
    header = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(secret, expected) or (header and not hmac.compare_digest(header, expected)):
        return HttpResponseForbidden()
    try:
        update = json.loads(request.body.decode() or "{}")
    except ValueError:
        return JsonResponse({"ok": True})
    msg = update.get("message") or {}
    chat_id = str((msg.get("chat") or {}).get("id") or "")
    text = (msg.get("text") or "").strip()
    if not chat_id or (msg.get("chat") or {}).get("type") != "private":
        return JsonResponse({"ok": True})

    if text.startswith("/start"):
        parts = text.split(maxsplit=1)
        token = parts[1].strip() if len(parts) > 1 else ""
        user = User.objects.filter(telegram_link_token=token, is_active=True).first() if token else None
        if user:
            User.objects.filter(telegram_chat_id=chat_id).exclude(pk=user.pk).update(telegram_chat_id="")
            user.telegram_chat_id = chat_id
            user.telegram_link_token = ""
            user.save(update_fields=["telegram_chat_id", "telegram_link_token"])
            send_message(chat_id, f"✅ {escape(user.full_name)}, bildirishnomalar ulandi.\n"
                                  "Ishlaringiz tasdiqlanganda yoki rad etilganda shu yerga xabar keladi.")
        else:
            send_message(chat_id, "Havola eskirgan yoki noto'g'ri.\n" + HELP)
    elif text.startswith("/stop"):
        n = User.objects.filter(telegram_chat_id=chat_id).update(telegram_chat_id="")
        send_message(chat_id, "🔕 Bildirishnomalar o'chirildi." if n else "Bu chat hech qaysi hisobga ulanmagan.")
    else:
        send_message(chat_id, HELP)
    return JsonResponse({"ok": True})
