import json
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from activities.models import Activity, Category

from . import telegram
from .models import Position, Role, User

TG = dict(TELEGRAM_BOT_TOKEN="123:abc", TELEGRAM_BOT_USERNAME="kafedra_test_bot", TELEGRAM_WEBHOOK_SECRET="s3cret")


@override_settings(**TG)
class TelegramTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT,
                                             telegram_chat_id="111")
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT)

    def _hook(self, text, chat_id=555, secret="s3cret"):
        body = {"message": {"chat": {"id": chat_id, "type": "private"}, "text": text}}
        return self.client.post(reverse("telegram_webhook", args=[secret]), json.dumps(body),
                                content_type="application/json", HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret)

    @mock.patch.object(telegram, "send_message")
    def test_link_flow(self, send):
        self.client.force_login(self.po)
        r = self.client.post(reverse("telegram_connect"))
        self.po.refresh_from_db()
        self.assertTrue(r["Location"].startswith("https://t.me/kafedra_test_bot?start="))
        token = self.po.telegram_link_token
        self.assertTrue(token)
        self.assertEqual(self._hook(f"/start {token}").status_code, 200)
        self.po.refresh_from_db()
        self.assertEqual((self.po.telegram_chat_id, self.po.telegram_link_token), ("555", ""))
        self.assertIn("ulandi", send.call_args[0][1])
        self._hook("/stop")
        self.po.refresh_from_db()
        self.assertEqual(self.po.telegram_chat_id, "")

    @mock.patch.object(telegram, "send_message")
    def test_bad_secret_and_bad_token(self, send):
        self.assertEqual(self._hook("/start x", secret="wrong").status_code, 403)
        self._hook("/start notvalid")
        self.assertIn("eskirgan", send.call_args[0][1])
        self.assertFalse(User.objects.filter(telegram_chat_id="555").exists())

    @mock.patch.object(telegram, "_send_async")
    def test_notifications_on_upload_and_review(self, send):
        self.po.telegram_chat_id = "222"
        self.po.save()
        self.client.force_login(self.po)
        cat = Category.objects.get(code="IL02")
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("activity_create"), {
                "category": cat.pk, "title": "Maqola <b>", "date": "2026-10-01", "quantity": "1",
                "file": SimpleUploadedFile("m.pdf", b"%PDF-1.4", content_type="application/pdf")})
        chat, text = send.call_args[0]
        self.assertEqual(chat, "111")                 # mudirga
        self.assertIn("Maqola &lt;b&gt;", text)        # HTML ekranlangan
        act = Activity.objects.get()
        self.client.force_login(self.mudir)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "reject", "comment": "Fayl yo'q"})
        chat, text = send.call_args[0]
        self.assertEqual(chat, "222")
        self.assertIn("rad etildi", text)
        self.assertIn("Fayl yo'q", text)

    @override_settings(TELEGRAM_BOT_TOKEN="")
    @mock.patch.object(telegram, "_send_async")
    def test_disabled_does_nothing(self, send):
        self.assertEqual(telegram.notify([self.mudir], "x"), 0)
        send.assert_not_called()
        self.client.force_login(self.po)
        self.assertEqual(self.client.post(reverse("telegram_connect")).status_code, 302)
        self.assertContains(self.client.get(reverse("profile_edit")), "hali sozlanmagan")
