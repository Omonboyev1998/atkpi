"""Telegram webhook va bot buyruqlarini o'rnatadi.

Sayt manzili SITE_URL yoki Render beradigan RENDER_EXTERNAL_URL dan olinadi.
"""
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse

from accounts import telegram


class Command(BaseCommand):
    help = "Telegram bot webhook'ini o'rnatadi (TELEGRAM_BOT_TOKEN kerak)."

    def handle(self, *args, **opts):
        if not telegram.enabled():
            raise CommandError("TELEGRAM_BOT_TOKEN berilmagan.")
        base = (os.environ.get("SITE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")
        if not base.startswith("https://"):
            raise CommandError("SITE_URL (https://...) yoki RENDER_EXTERNAL_URL topilmadi.")
        url = base + reverse("telegram_webhook", args=[telegram.webhook_secret()])
        res = telegram.api_call("setWebhook", url=url, secret_token=telegram.webhook_secret(),
                                allowed_updates=["message"], drop_pending_updates=True)
        if not res or not res.get("ok"):
            raise CommandError(f"setWebhook muvaffaqiyatsiz: {res}")
        telegram.api_call("setMyCommands", commands=[
            {"command": "start", "description": "Bildirishnomalarni ulash"},
            {"command": "stop", "description": "Bildirishnomalarni o'chirish"},
        ])
        me = telegram.api_call("getMe") or {}
        username = (me.get("result") or {}).get("username", "")
        if username and settings.TELEGRAM_BOT_USERNAME and username.lower() != settings.TELEGRAM_BOT_USERNAME.lower():
            self.stdout.write(self.style.WARNING(
                f"Diqqat: TELEGRAM_BOT_USERNAME={settings.TELEGRAM_BOT_USERNAME}, lekin token @{username} botiga tegishli."))
        self.stdout.write(self.style.SUCCESS(f"Telegram webhook o'rnatildi: @{username or '?'} → {base}/telegram/..."))
