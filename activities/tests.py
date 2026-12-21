import shutil
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Position, Role, User

from .models import AcademicYear, Activity, Category, IndividualNorm, PlanNorm, Status
from .services import user_progress
from .shir_import import parse_norm

MEDIA = tempfile.mkdtemp()


@override_settings(STORAGES={
    "default": {"BACKEND": "activities.storage.DatabaseStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class DatabaseStorageTests(TestCase):
    """FILE_STORAGE=db rejimi: fayl bazada saqlanadi va view orqali o'qiladi."""

    def test_upload_download_delete(self):
        from .models import StoredFile

        call_command("seed_shir", verbosity=0)
        po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT)
        mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        self.client.force_login(po)
        cat = Category.objects.get(code="IL02")
        r = self.client.post(reverse("activity_create"), {
            "category": cat.pk, "title": "Maqola", "date": "2026-10-01", "quantity": "1",
            "file": SimpleUploadedFile("maqola.pdf", b"%PDF-1.4 db-test", content_type="application/pdf"),
        })
        self.assertEqual(r.status_code, 302)
        act = Activity.objects.get()
        self.assertTrue(StoredFile.objects.filter(name=act.file.name).exists())
        self.assertEqual(StoredFile.objects.get(name=act.file.name).size, len(b"%PDF-1.4 db-test"))

        self.client.force_login(mudir)
        r = self.client.get(reverse("activity_file", args=[act.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 db-test")

        self.client.force_login(po)
        self.client.post(reverse("activity_delete", args=[act.pk]))
        self.assertFalse(StoredFile.objects.exists())


class EnsureAdminTests(TestCase):
    def test_creates_once(self):
        import os
        from unittest import mock

        env = {"DJANGO_SUPERUSER_USERNAME": "boss", "DJANGO_SUPERUSER_PASSWORD": "Kuchli-parol-2026",
               "DJANGO_SUPERUSER_EMAIL": "boss@example.com"}
        with mock.patch.dict(os.environ, env):
            call_command("ensure_admin", verbosity=0)
            call_command("ensure_admin", verbosity=0)  # ikkinchi marta xato bermasligi kerak
        u = User.objects.get(username="boss")
        self.assertTrue(u.is_admin_role and u.is_superuser and u.check_password("Kuchli-parol-2026"))


class ParseNormTests(TestCase):
    def test_values(self):
        self.assertEqual(parse_norm(2), (Decimal("2"), "2"))
        self.assertEqual(parse_norm("1*")[0], Decimal("1"))
        self.assertEqual(parse_norm("5 MHT"), (Decimal("5"), "5 MHT"))
        self.assertEqual(parse_norm("+1")[0], Decimal("1"))
        self.assertEqual(parse_norm("Biriktirilgan talabalar soniga nisbatan kamida \n1 dona")[0], Decimal("1"))
        self.assertEqual(parse_norm(None), (None, ""))
        self.assertEqual(parse_norm("   "), (None, ""))


class SeedTests(TestCase):
    def test_seed_from_bundled_excel(self):
        call_command("seed_shir", verbosity=0)
        year = AcademicYear.objects.get(name="2026-2027")
        self.assertTrue(year.is_current)
        self.assertEqual(Category.objects.count(), 25)
        # Professor: OAK jurnallari — 2 ta, xo'jalik shartnoma — "5 MHT"
        n = PlanNorm.objects.get(year=year, position=Position.PROFESSOR, category__code="IL02")
        self.assertEqual(n.value, 2)
        n = PlanNorm.objects.get(year=year, position=Position.PROFESSOR, category__code="IL06")
        self.assertEqual(n.text, "5 MHT")
        # Stajor-o'qituvchida darslik rejasi yo'q
        self.assertFalse(PlanNorm.objects.filter(year=year, position=Position.STAJOR, category__code="OQ01").exists())
        self.assertIn("1**", year.notes)


@override_settings(MEDIA_ROOT=MEDIA)
class FlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT,
                                             last_name="Karimov", first_name="A")
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT,
                                          last_name="Aliyeva", first_name="D")
        cls.po2 = User.objects.create_user("po2", password="x", role=Role.PO, position=Position.KATTA)
        cls.cat = Category.objects.get(code="IL02")  # OAK maqola: assistentga reja 1

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def _upload(self, user, **extra):
        self.client.force_login(user)
        data = {"category": self.cat.pk, "title": "Maqola", "date": "2026-10-01", "quantity": "1",
                "file": SimpleUploadedFile("maqola.pdf", b"%PDF-1.4 test", content_type="application/pdf")}
        data.update(extra)
        return self.client.post(reverse("activity_create"), data)

    def test_upload_review_progress(self):
        r = self._upload(self.po)
        self.assertEqual(r.status_code, 302)
        act = Activity.objects.get()
        self.assertEqual(act.status, Status.PENDING)
        self.assertEqual(act.original_filename, "maqola.pdf")
        self.assertIsNone(next(x for x in user_progress(self.po, self.year)["rows"] if x.category == self.cat).percent or None)

        self.client.force_login(self.mudir)
        r = self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "approve", "comment": ""})
        self.assertEqual(r.status_code, 302)
        act.refresh_from_db()
        self.assertEqual(act.status, Status.APPROVED)
        row = next(x for x in user_progress(self.po, self.year)["rows"] if x.category == self.cat)
        self.assertEqual(row.percent, 100)

        # Tasdiqlangan ishni o'qituvchi tahrirlay olmaydi
        self.client.force_login(self.po)
        self.assertEqual(self.client.get(reverse("activity_edit", args=[act.pk])).status_code, 403)

    def test_file_required(self):
        r = self._upload(self.po, file="")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Activity.objects.exists())

    def test_bad_extension_rejected(self):
        r = self._upload(self.po, file=SimpleUploadedFile("x.exe", b"MZ"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Activity.objects.exists())

    def test_reject_needs_comment(self):
        self._upload(self.po)
        act = Activity.objects.get()
        self.client.force_login(self.mudir)
        self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "reject", "comment": ""})
        act.refresh_from_db()
        self.assertEqual(act.status, Status.PENDING)

    def test_mudir_cannot_approve_own(self):
        self._upload(self.mudir)
        act = Activity.objects.get()
        self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "approve"})
        act.refresh_from_db()
        self.assertEqual(act.status, Status.PENDING)
        self.client.force_login(self.admin)
        self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "approve"})
        act.refresh_from_db()
        self.assertEqual(act.status, Status.APPROVED)

    def test_permissions(self):
        self._upload(self.po)
        act = Activity.objects.get()
        self.client.force_login(self.po2)
        self.assertEqual(self.client.get(reverse("activity_detail", args=[act.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("activity_file", args=[act.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("review_queue")).status_code, 403)
        self.assertEqual(self.client.get(reverse("report")).status_code, 403)
        self.assertEqual(self.client.get(reverse("user_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("teacher_detail", args=[self.po.pk])).status_code, 403)
        self.client.force_login(self.mudir)
        self.assertEqual(self.client.get(reverse("activity_file", args=[act.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("user_list")).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_pages_render(self):
        self._upload(self.po)
        for user, names in [
            (self.po, ["dashboard", "activity_list", "activity_create", "plan", "profile_edit"]),
            (self.mudir, ["dashboard", "review_queue", "teacher_list", "report", "plan"]),
            (self.admin, ["dashboard", "user_list", "user_create", "plan_edit", "plan_import", "report"]),
        ]:
            self.client.force_login(user)
            for name in names:
                with self.subTest(user=user.username, page=name):
                    self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("report_export"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        r = self.client.get(reverse("teacher_export", args=[self.po.pk]))
        self.assertEqual(r.status_code, 200)

    def test_admin_creates_user(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("user_create"), {
            "username": "yangi", "role": "po", "last_name": "Test", "first_name": "T", "position": "",
            "employment_type": "asosiy", "rate": "1", "is_active": "on", "password": "Kuchli-parol-2026",
        })
        self.assertEqual(r.status_code, 200)  # lavozim majburiy
        r = self.client.post(reverse("user_create"), {
            "username": "yangi", "role": "po", "last_name": "Test", "first_name": "T", "position": "dotsent",
            "employment_type": "asosiy", "rate": "1", "is_active": "on", "password": "Kuchli-parol-2026",
        })
        self.assertEqual(r.status_code, 302)
        u = User.objects.get(username="yangi")
        self.assertTrue(u.check_password("Kuchli-parol-2026"))
        self.assertFalse(u.is_staff)


class RatePlanTests(TestCase):
    """Stavka bo'yicha reja va individual reja."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.PROFESSOR,
                                          rate=Decimal("0.5"))

    def _row(self, user, code):
        return next(r for r in user_progress(user, self.year)["rows"] if r.category.code == code)

    def test_scale_by_rate(self):
        from .services import scale_by_rate
        self.assertEqual(scale_by_rate(Decimal(2), Decimal("0.5")), 1)
        self.assertEqual(scale_by_rate(Decimal(1), Decimal("0.5")), 1)     # kamida 1
        self.assertEqual(scale_by_rate(Decimal(5), Decimal("0.5")), 3)     # 2.5 -> 3
        self.assertEqual(scale_by_rate(Decimal(4), Decimal("1.5")), 6)
        self.assertEqual(scale_by_rate(Decimal(2), Decimal("1")), 2)
        self.assertIsNone(scale_by_rate(Decimal(0), Decimal("0.5")))

    def test_half_rate_professor(self):
        row = self._row(self.po, "IL02")   # Professor: OAK maqola 2 ta
        self.assertEqual(row.plan, 1)
        self.assertEqual(row.plan_source, "rate")
        row = self._row(self.po, "IL06")   # "5 MHT" -> 3
        self.assertEqual(row.plan, 3)

    def test_individual_override(self):
        self.client.force_login(self.mudir)
        cat = Category.objects.get(code="IL02")
        cat2 = Category.objects.get(code="OQ01")
        r = self.client.post(reverse("plan_individual", args=[self.po.pk]),
                             {f"v_{cat.pk}": "3", f"c_{cat.pk}": "Kelishilgan", f"v_{cat2.pk}": "0"})
        self.assertEqual(r.status_code, 302)
        row = self._row(self.po, "IL02")
        self.assertEqual((row.plan, row.plan_source), (3, "individual"))
        self.assertIn("Kelishilgan", row.plan_title)
        row = self._row(self.po, "OQ01")
        self.assertIsNone(row.plan)
        self.assertIsNone(row.percent)
        # bo'sh qoldirilsa standartga qaytadi
        self.client.post(reverse("plan_individual", args=[self.po.pk]), {f"v_{cat.pk}": ""})
        self.assertEqual(self._row(self.po, "IL02").plan_source, "rate")

    def test_invalid_value_not_saved(self):
        self.client.force_login(self.mudir)
        cat = Category.objects.get(code="IL02")
        r = self.client.post(reverse("plan_individual", args=[self.po.pk]), {f"v_{cat.pk}": "abc"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(IndividualNorm.objects.exists())

    def test_mudir_cannot_override_own(self):
        self.client.force_login(self.mudir)
        self.assertEqual(self.client.get(reverse("plan_individual", args=[self.mudir.pk])).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("plan_individual", args=[self.mudir.pk])).status_code, 200)
        self.client.force_login(self.po)
        self.assertEqual(self.client.get(reverse("plan_individual", args=[self.po.pk])).status_code, 403)

    def test_report_and_export_use_resolved_plan(self):
        self.client.force_login(self.mudir)
        self.assertEqual(self.client.get(reverse("report")).status_code, 200)
        self.assertEqual(self.client.get(reverse("report_export")).status_code, 200)
        self.assertEqual(self.client.get(reverse("teacher_export", args=[self.po.pk])).status_code, 200)
