import shutil
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Position, Role, User

from .models import AcademicYear, Activity, Category, IndividualNorm, PlanNorm, Status
from .services import kafedra_progress, user_progress
from .shir_import import parse_norm

MEDIA = tempfile.mkdtemp()


def approve_data(act, **extra):
    """Tasdiqlash uchun POST ma'lumoti: tekshiruv ro'yxatining barcha bandlari belgilangan."""
    act.refresh_from_db()
    return {"decision": "approve", "checks": act.checklist_items(), **extra}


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
        self.assertEqual(r["X-Frame-Options"], "SAMEORIGIN")  # PDF iframe ichida ochilishi uchun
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
        r = self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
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
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
        act.refresh_from_db()
        self.assertEqual(act.status, Status.PENDING)
        self.client.force_login(self.admin)
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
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


@override_settings(MEDIA_ROOT=MEDIA)
class CoAuthorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.a = User.objects.create_user("a", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.b = User.objects.create_user("b", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.c = User.objects.create_user("c", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.cat = Category.objects.get(code="IL02")

    def _upload(self, owner, co):
        self.client.force_login(owner)
        r = self.client.post(reverse("activity_create"), {
            "category": self.cat.pk, "title": "Birgalikdagi maqola", "date": "2026-10-01", "quantity": "1",
            "co_users": [u.pk for u in co],
            "file": SimpleUploadedFile("m.pdf", b"%PDF-1.4", content_type="application/pdf")})
        self.assertEqual(r.status_code, 302)
        return Activity.objects.latest("pk")

    def _done(self, user):
        return next(r for r in user_progress(user, self.year)["rows"] if r.category == self.cat).done

    def test_credit_goes_to_all_authors_after_approval(self):
        act = self._upload(self.a, [self.b])
        self.assertEqual(list(act.co_users.all()), [self.b])
        self.assertEqual(self._done(self.b), 0)
        row_b = next(r for r in user_progress(self.b, self.year)["rows"] if r.category == self.cat)
        self.assertEqual(row_b.pending, 1)
        self.client.force_login(self.mudir)
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
        self.assertEqual((self._done(self.a), self._done(self.b), self._done(self.c)), (1, 1, 0))
        _, results = kafedra_progress(self.year)
        by_user = {r["user"].pk: r for r in results}
        row = next(x for x in by_user[self.b.pk]["rows"] if x.category == self.cat)
        self.assertEqual(row.done, 1)

    def test_coauthor_can_view_but_not_edit(self):
        act = self._upload(self.a, [self.b])
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(reverse("activity_detail", args=[act.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("activity_file", args=[act.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("activity_edit", args=[act.pk])).status_code, 403)
        self.assertContains(self.client.get(reverse("activity_list")), "hammuallif")
        self.client.force_login(self.c)
        self.assertEqual(self.client.get(reverse("activity_detail", args=[act.pk])).status_code, 403)

    def test_mudir_coauthor_cannot_approve(self):
        act = self._upload(self.a, [self.mudir])
        self.client.force_login(self.mudir)
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
        act.refresh_from_db()
        self.assertEqual(act.status, Status.PENDING)
        self.assertNotContains(self.client.get(reverse("review_queue")), "Birgalikdagi maqola")
        self.client.force_login(self.admin)
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
        act.refresh_from_db()
        self.assertEqual(act.status, Status.APPROVED)


class PdfReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT,
                                             last_name="Karimov", first_name="Akmal")
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT,
                                          last_name="Gʻulomova", first_name="Oʻgiloy")
        cls.po2 = User.objects.create_user("po2", password="x", role=Role.PO, position=Position.KATTA)
        year = AcademicYear.objects.get()
        Activity.objects.create(user=cls.po, year=year, category=Category.objects.get(code="IL02"), title="Maqola",
                                date="2026-10-01", status=Status.APPROVED)

    def test_pdfs(self):
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("report_pdf"))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        r = self.client.get(reverse("teacher_pdf", args=[self.po.pk]))
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.client.force_login(self.po)
        self.assertEqual(self.client.get(reverse("teacher_pdf", args=[self.po.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("report_pdf")).status_code, 403)
        self.client.force_login(self.po2)
        self.assertEqual(self.client.get(reverse("teacher_pdf", args=[self.po.pk])).status_code, 403)


class ExtractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT)

    def _pdf(self, lines):
        from io import BytesIO
        from reportlab.pdfgen import canvas
        buf = BytesIO()
        c = canvas.Canvas(buf)
        y = 780
        for line in lines:
            c.drawString(60, y, line)
            y -= 20
        c.save()
        return buf.getvalue()

    def _post(self, raw, name="m.pdf"):
        self.client.force_login(self.po)
        return self.client.post(reverse("activity_extract"),
                                {"file": SimpleUploadedFile(name, raw, content_type="application/pdf")}).json()

    @override_settings(ANTHROPIC_API_KEY="")
    def test_text_and_crossref(self):
        from unittest import mock
        from . import extract
        raw = self._pdf(["Proceedings of the International Conference on AI", "",
                         "Deep learning methods for crop disease detection",
                         "DOI: 10.1234/abcd.2026.001", "Published 12.05.2026"])
        with mock.patch.object(extract, "crossref", return_value={}) as cr:
            data = self._post(raw)
        cr.assert_called_once_with("10.1234/abcd.2026.001")
        f = data["fields"]
        self.assertEqual(data["method"], "matn")
        self.assertEqual(f["date"], "2026-05-12")
        self.assertEqual(f["title"], "Deep learning methods for crop disease detection")
        self.assertEqual(f["source"], "Proceedings of the International Conference on AI")
        self.assertEqual(f["link"], "https://doi.org/10.1234/abcd.2026.001")
        self.assertEqual(f["category"], Category.objects.get(code="IL03").pk)
        with mock.patch.object(extract, "crossref", return_value={
                "title": "Official title", "source": "AI Journal", "date": "2026-03-01", "co_authors": "Doe J, Roe R"}):
            data = self._post(raw)
        self.assertEqual(data["method"], "crossref")
        self.assertEqual((data["fields"]["title"], data["fields"]["source"]), ("Official title", "AI Journal"))

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_claude_result_is_sanitised(self):
        from unittest import mock
        from . import extract
        fake = {"title": "  Sun'iy  intellekt ", "source": "OAK jurnali", "date": "2026-13-40", "doi": "not a doi",
                "url": "javascript:alert(1)", "co_authors": "A, B", "category_code": "IL02"}
        with mock.patch.object(extract, "ask_claude", return_value=fake) as ask:
            data = self._post(b"\x89PNG fake", name="scan.png")
        self.assertTrue(ask.called)
        f = data["fields"]
        self.assertEqual(data["method"], "ai")
        self.assertEqual(f["title"], "Sun'iy intellekt")
        self.assertNotIn("date", f)      # noto'g'ri sana tashlab yuboriladi
        self.assertNotIn("link", f)      # xavfli havola tashlab yuboriladi
        self.assertEqual(f["category"], Category.objects.get(code="IL02").pk)
        # API xatosi bo'lsa matn usuliga qaytadi
        with mock.patch.object(extract, "ask_claude", side_effect=ValueError("x")):
            data = self._post(self._pdf(["Darslik: Algoritmlar asoslari"]))
        self.assertEqual(data["method"], "matn")

    @override_settings(ANTHROPIC_API_KEY="")
    def test_rejects_other_types_and_anonymous(self):
        self.client.force_login(self.po)
        r = self.client.post(reverse("activity_extract"), {"file": SimpleUploadedFile("a.docx", b"PK")}).json()
        self.assertFalse(r["ok"])
        r = self.client.post(reverse("activity_extract"), {"file": SimpleUploadedFile("a.png", b"\x89PNG")}).json()
        self.assertIn("sozlanmagan", r["message"])
        self.client.logout()
        self.assertEqual(self.client.post(reverse("activity_extract")).status_code, 302)



@override_settings(MEDIA_ROOT=MEDIA)
class ReviewWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.cat = Category.objects.get(code="IL02")

    def _act(self, **kw):
        return Activity.objects.create(user=self.po, year=self.year, category=self.cat, title=kw.pop("title", "Maqola"),
                                       date="2026-10-01", **kw)

    def test_checklist_required_for_approval(self):
        act = self._act()
        self.assertIn("Jurnal OAK ro'yxatida", act.checklist_items())
        self.client.force_login(self.mudir)
        r = self.client.post(reverse("activity_detail", args=[act.pk]),
                             {"decision": "approve", "checks": act.checklist_items()[:1]})
        self.assertEqual(r.status_code, 200)
        act.refresh_from_db()
        self.assertEqual(act.status, Status.PENDING)
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
        act.refresh_from_db()
        self.assertEqual(act.status, Status.APPROVED)
        self.assertEqual(act.review_checklist, act.checklist_items())

    def test_revision_flow_and_history(self):
        act = self._act()
        self.client.force_login(self.mudir)
        r = self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "revision", "comment": ""})
        self.assertEqual(r.status_code, 200)  # izohsiz bo'lmaydi
        self.client.post(reverse("activity_detail", args=[act.pk]),
                         {"decision": "revision", "comment": "Mundarija sahifasini qo'shing"})
        act.refresh_from_db()
        self.assertEqual(act.status, Status.REVISION)
        self.client.force_login(self.po)
        self.assertContains(self.client.get(reverse("dashboard")), "tuzatishga qaytarilgan")
        r = self.client.post(reverse("activity_edit", args=[act.pk]), {
            "category": self.cat.pk, "title": "Maqola (tuzatilgan)", "date": "2026-10-01", "quantity": "1",
            "file": SimpleUploadedFile("m.pdf", b"%PDF-1.4", content_type="application/pdf")})
        self.assertEqual(r.status_code, 302)
        act.refresh_from_db()
        self.assertEqual(act.status, Status.PENDING)
        actions = list(act.logs.order_by("created_at", "pk").values_list("action", flat=True))
        self.assertEqual(actions, ["revision", "updated"])

    def test_rejected_cannot_be_edited_but_can_be_deleted(self):
        act = self._act(status=Status.REJECTED)
        self.client.force_login(self.po)
        self.assertEqual(self.client.get(reverse("activity_edit", args=[act.pk])).status_code, 403)
        self.client.post(reverse("activity_delete", args=[act.pk]))
        self.assertFalse(Activity.objects.filter(pk=act.pk).exists())
        from .models import ActivityLog
        self.assertTrue(ActivityLog.objects.filter(action="deleted", activity_title="Maqola").exists())

    def test_quantity_adjusted_on_approval(self):
        act = self._act(quantity=3)
        self.client.force_login(self.mudir)
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act, quantity="2"))
        act.refresh_from_db()
        self.assertEqual((act.status, act.quantity), (Status.APPROVED, 2))
        self.assertTrue(act.logs.filter(action="quantity", comment="3 → 2").exists())

    def test_bulk_approve(self):
        a1, a2 = self._act(title="A"), self._act(title="B")
        own = Activity.objects.create(user=self.mudir, year=self.year, category=self.cat, title="Mudirniki",
                                      date="2026-10-01")
        self.client.force_login(self.mudir)
        self.client.post(reverse("review_bulk"), {"ids": [a1.pk, a2.pk, own.pk]})
        for a in (a1, a2, own):
            a.refresh_from_db()
        self.assertEqual((a1.status, a2.status, own.status), (Status.APPROVED, Status.APPROVED, Status.PENDING))
        self.assertTrue(a1.logs.filter(action="approved", data__bulk=True).exists())
        self.assertEqual(self.client.get(reverse("audit_log")).status_code, 200)
        self.client.force_login(self.po)
        self.assertEqual(self.client.get(reverse("audit_log")).status_code, 403)
        self.assertEqual(self.client.post(reverse("review_bulk"), {"ids": [a1.pk]}).status_code, 403)


class ControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT,
                                          first_name="Dilnoza")

    def test_expected_percent(self):
        from datetime import date
        from .control import expected_percent, lag_status
        from .models import Checkpoint
        y = self.year
        self.assertEqual(expected_percent(y, y.start_date), 0)
        self.assertEqual(expected_percent(y, y.end_date), 100)
        Checkpoint.objects.create(year=y, title="1-semestr", date=date(2027, 1, 31), target_percent=50)
        self.assertEqual(expected_percent(y, date(2027, 1, 31)), 50)
        mid = expected_percent(y, date(2026, 11, 15))
        self.assertTrue(20 < mid < 30, mid)
        self.assertEqual(lag_status(40, 50), ("risk", -10))
        self.assertEqual(lag_status(20, 50), ("behind", -30))
        self.assertEqual(lag_status(60, 50), ("ok", 10))

    def test_checkpoint_crud_and_validation(self):
        self.client.force_login(self.mudir)
        r = self.client.post(reverse("checkpoints"), {"title": "X", "date": "2030-01-01", "target_percent": 50})
        self.assertEqual(r.status_code, 200)  # yil tashqarisi
        self.client.post(reverse("checkpoints"), {"title": "1-semestr", "date": "2027-01-31", "target_percent": 50})
        cp = self.year.checkpoints.get()
        self.assertContains(self.client.get(reverse("checkpoints")), "1-semestr")
        self.client.post(reverse("checkpoint_delete", args=[cp.pk]))
        self.assertFalse(self.year.checkpoints.exists())
        self.client.force_login(self.po)
        self.assertEqual(self.client.get(reverse("checkpoints")).status_code, 403)

    def test_reminder_and_notifications(self):
        from .models import Notification
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("reminder") + f"?ids={self.po.pk}")
        self.assertContains(r, "Hurmatli Dilnoza")
        self.client.post(reverse("reminder"), {"ids": [self.po.pk], "personal": "1", "back": "https://evil.com/"})
        n = Notification.objects.get(user=self.po)
        self.assertIn("Dilnoza", n.text)
        self.client.post(reverse("reminder"), {"ids": [self.po.pk], "text": "Umumiy xabar"})
        self.assertTrue(Notification.objects.filter(user=self.po, text="Umumiy xabar").exists())
        # o'qituvchi qo'ng'iroqchada ko'radi va o'qiydi
        self.client.force_login(self.po)
        r = self.client.get(reverse("dashboard"))
        self.assertEqual(r.context["unread_count"], 2)
        r = self.client.get(reverse("notification_open", args=[n.pk]))
        self.assertEqual(r.status_code, 302)
        n.refresh_from_db()
        self.assertIsNotNone(n.read_at)
        self.client.post(reverse("notifications_read_all"))
        self.assertFalse(Notification.objects.filter(user=self.po, read_at__isnull=True).exists())
        self.assertEqual(self.client.get(reverse("reminder")).status_code, 403)

    def test_in_app_notifications_on_upload_and_review(self):
        from .models import Notification
        self.client.force_login(self.po)
        cat = Category.objects.get(code="IL02")
        self.client.post(reverse("activity_create"), {
            "category": cat.pk, "title": "Maqola", "date": "2026-10-01", "quantity": "1",
            "file": SimpleUploadedFile("m.pdf", b"%PDF-1.4", content_type="application/pdf")})
        self.assertTrue(Notification.objects.filter(user=self.mudir, text__contains="Maqola").exists())
        act = Activity.objects.get()
        self.client.force_login(self.mudir)
        self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "revision", "comment": "Sahifa yo'q"})
        n = Notification.objects.filter(user=self.po).latest("pk")
        self.assertEqual(n.kind, "warning")
        self.assertIn("Sahifa yo'q", n.text)

    def test_dashboard_laggards_and_docs_control(self):
        from .models import Checkpoint
        from datetime import date
        Checkpoint.objects.create(year=self.year, title="Boshidan", date=self.year.start_date.replace(day=2),
                                  target_percent=90)
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("dashboard"))
        self.assertIn(self.po.pk, [x["user"].pk for x in r.context["laggards"]])
        r = self.client.get(reverse("documents_control"))
        self.assertEqual(r.status_code, 200)
        row = next(x for x in r.context["rows"] if x["user"].pk == self.po.pk)
        self.assertTrue(row["course_due"])
        self.assertFalse(row["has_id"])
        call_command("send_reminders", "--dry-run", verbosity=0)
        self.client.force_login(self.po)
        self.assertEqual(self.client.get(reverse("documents_control")).status_code, 403)


@override_settings(MEDIA_ROOT=MEDIA)
class TaskTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.a = User.objects.create_user("a", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.b = User.objects.create_user("b", password="x", role=Role.PO, position=Position.ASSISTENT)

    def _create(self, **extra):
        from datetime import date, timedelta
        self.client.force_login(self.mudir)
        data = {"title": "Ma'rifat soati o'tkazish", "deadline": (date.today() + timedelta(days=7)).isoformat(),
                "assignees": [self.a.pk, self.b.pk]}
        data.update(extra)
        r = self.client.post(reverse("task_create"), data)
        self.assertEqual(r.status_code, 302, getattr(r, "context", {}) and r.context["form"].errors)
        from .models import Task
        return Task.objects.latest("pk")

    def test_task_with_category_completed_by_approval(self):
        from .models import Notification, TaskAssignment
        cat = Category.objects.get(code="MM01")
        task = self._create(category=cat.pk)
        self.assertEqual(Notification.objects.filter(kind="task").count(), 2)
        asg = TaskAssignment.objects.get(task=task, user=self.a)
        self.client.force_login(self.a)
        r = self.client.get(reverse("activity_create") + f"?task={asg.pk}")
        self.assertEqual(r.context["form"].initial["category"], cat.pk)
        r = self.client.post(reverse("activity_create") + f"?task={asg.pk}", {
            "category": cat.pk, "title": task.title, "date": "2026-11-01", "quantity": "1",
            "file": SimpleUploadedFile("m.pdf", b"%PDF-1.4", content_type="application/pdf")})
        asg.refresh_from_db()
        self.assertEqual(asg.state, "submitted")
        act = asg.activity
        self.client.force_login(self.mudir)
        self.client.post(reverse("activity_detail", args=[act.pk]), {"decision": "revision", "comment": "Rasm yo'q"})
        asg.refresh_from_db()
        self.assertEqual(asg.state, "progress")
        act.status = Status.PENDING
        act.save()
        self.client.post(reverse("activity_detail", args=[act.pk]), approve_data(act))
        asg.refresh_from_db()
        self.assertEqual(asg.state, "done")
        self.assertIsNotNone(asg.completed_at)

    def test_task_without_category_note_flow(self):
        from .models import TaskAssignment
        task = self._create(title="Kafedra yig'ilishi bayonnomasini topshirish")
        asg = TaskAssignment.objects.get(task=task, user=self.b)
        self.client.force_login(self.b)
        self.client.post(reverse("assignment_action", args=[asg.pk]), {"action": "start"})
        asg.refresh_from_db()
        self.assertEqual(asg.state, "progress")
        self.client.post(reverse("assignment_action", args=[asg.pk]), {"action": "submit", "note": ""})
        asg.refresh_from_db()
        self.assertEqual(asg.state, "progress")  # izohsiz bo'lmaydi
        self.client.post(reverse("assignment_action", args=[asg.pk]), {"action": "submit", "note": "Topshirildi"})
        asg.refresh_from_db()
        self.assertEqual(asg.state, "submitted")
        # boshqa o'qituvchi birovning topshirig'iga tegolmaydi
        self.client.force_login(self.a)
        self.assertEqual(self.client.post(reverse("assignment_action", args=[asg.pk]), {"action": "start"}).status_code, 403)
        self.client.force_login(self.mudir)
        self.client.post(reverse("assignment_review", args=[asg.pk]), {"decision": "return", "feedback": "Imzo yo'q"})
        asg.refresh_from_db()
        self.assertEqual((asg.state, asg.feedback), ("progress", "Imzo yo'q"))
        asg.state = "submitted"
        asg.save()
        self.client.post(reverse("assignment_review", args=[asg.pk]), {"decision": "accept"})
        asg.refresh_from_db()
        self.assertEqual(asg.state, "done")

    def test_pages_and_permissions(self):
        from datetime import date
        task = self._create()
        self.client.force_login(self.mudir)
        for name, args in [("task_list", []), ("task_board", []), ("task_detail", [task.pk])]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 200)
        self.assertEqual(self.client.get(reverse("task_list") + "?f=overdue").status_code, 200)
        r = self.client.post(reverse("task_create"), {"title": "X", "deadline": "2020-01-01", "assignees": [self.a.pk]})
        self.assertEqual(r.status_code, 200)  # o'tgan muddat
        self.client.force_login(self.a)
        r = self.client.get(reverse("my_tasks"))
        self.assertContains(r, "Ma&#x27;rifat soati")
        self.assertEqual(self.client.get(reverse("dashboard")).context["active_task_count"], 1)
        self.assertEqual(self.client.get(reverse("task_list")).status_code, 403)
        call_command("send_reminders", "--dry-run", verbosity=0)


class EvaluationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.a = User.objects.create_user("a", password="x", role=Role.PO, position=Position.ASSISTENT,
                                         first_name="Ali", last_name="Valiyev")
        cls.b = User.objects.create_user("b", password="x", role=Role.PO, position=Position.ASSISTENT,
                                         first_name="Bobur", last_name="Karimov")
        cls.cat = Category.objects.get(code="IL01")
        cls.cat.points = Decimal("10")
        cls.cat.save()
        y1 = cls.year.start_date.year
        def act(user, d, q="1", co=()):
            x = Activity.objects.create(user=user, year=cls.year, category=cls.cat, title="Maqola & <tadqiqot>",
                                        date=d, quantity=Decimal(q), status=Status.APPROVED)
            x.co_users.set(co)
            return x
        act(cls.a, date(y1, 11, 10), "2")             # 1-semestr: 20 ball
        act(cls.a, date(y1 + 1, 3, 5), "1", [cls.b])  # 2-semestr: 10 ball, b ham oladi
        Activity.objects.create(user=cls.b, year=cls.year, category=cls.cat, title="Kutilmoqda",
                                date=date(y1, 12, 1), quantity=5, status=Status.PENDING)

    def test_points_seeded(self):
        self.assertTrue(Category.objects.exclude(points=1).exists())

    def test_kpi_and_rating(self):
        from .services import kpi_scores, rating
        s = kpi_scores(self.year, [self.a, self.b])
        self.assertEqual(s[self.a.pk], Decimal("30"))
        self.assertEqual(s[self.b.pk], Decimal("10"))
        rows, _ = rating(self.year)
        top = rows[0]
        self.assertEqual(top["user"], self.a)
        self.assertEqual((top["sem1"], top["sem2"]), (Decimal("20"), Decimal("10")))
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("rating"))
        self.assertContains(r, "Valiyev")
        # reyting barcha o'qituvchilarga ochiq, o'z o'rni ko'rsatiladi
        self.client.force_login(self.a)
        r = self.client.get(reverse("rating"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["me"]["rank"], 1)
        self.assertNotContains(r, "1-sem.")  # semestr kesimi faqat mudirga
        self.assertIn("my_rank", self.client.get(reverse("dashboard")).context)

    def test_periodic_report_pdf(self):
        from .models import PeriodicReport
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("periodic_report_list"))
        self.assertContains(r, "1-semestr")
        r = self.client.post(reverse("periodic_report_list"), {
            "title": "Noyabr & dekabr", "start_date": f"{self.year.start_date.year}-11-01",
            "end_date": f"{self.year.start_date.year}-12-31", "conclusion": "Ishlar <yaxshi>.\nDavom etamiz."})
        self.assertEqual(r.status_code, 302)
        rep = PeriodicReport.objects.get()
        r = self.client.get(reverse("periodic_report_pdf", args=[rep.pk]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        bad = self.client.post(reverse("periodic_report_list"), {
            "title": "x", "start_date": "2026-12-31", "end_date": "2026-01-01"})
        self.assertEqual(bad.status_code, 200)
        self.assertEqual(PeriodicReport.objects.count(), 1)

    def test_teacher_notes(self):
        from .models import Notification, TeacherNote
        self.client.force_login(self.mudir)
        url = reverse("note_add", args=[self.a.pk])
        self.client.post(url, {"kind": "warning", "text": "Ilmiy reja orqada", "visible_to_teacher": "on"})
        self.client.post(url, {"kind": "advice", "text": "Ichki qayd matni"})
        self.assertEqual(TeacherNote.objects.count(), 2)
        self.assertEqual(Notification.objects.filter(user=self.a).count(), 1)
        self.client.force_login(self.a)
        r = self.client.get(reverse("teacher_detail", args=[self.a.pk]))
        self.assertContains(r, "Ilmiy reja orqada")
        self.assertNotContains(r, "Ichki qayd matni")
        self.assertEqual(self.client.post(url, {"kind": "praise", "text": "o'zimga"}).status_code, 403)
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("teacher_detail", args=[self.a.pk]))
        self.assertContains(r, "Ichki qayd matni")
        note = TeacherNote.objects.get(text="Ichki qayd matni")
        self.client.post(reverse("note_delete", args=[note.pk]))
        self.assertEqual(TeacherNote.objects.count(), 1)


class DelegationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.a = User.objects.create_user("a", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.b = User.objects.create_user("b", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.c = User.objects.create_user("c", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.ilmiy = Category.objects.get(code="IL01")
        cls.mm = Category.objects.get(code="MM01")

    def _act(self, user, cat):
        return Activity.objects.create(user=user, year=self.year, category=cat, title="Ish", date=date(2026, 11, 1),
                                       quantity=1, status=Status.PENDING)

    def test_group_reviewer_scope(self):
        from .models import Notification
        self.client.force_login(self.mudir)
        r = self.client.post(reverse("delegation"), {"r-user": self.a.pk, "r-group": "ilmiy"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Notification.objects.filter(user=self.a).exists())
        il_b, mm_b, il_a = self._act(self.b, self.ilmiy), self._act(self.b, self.mm), self._act(self.a, self.ilmiy)
        a = User.objects.get(pk=self.a.pk)
        self.assertTrue(a.is_group_reviewer)
        self.assertFalse(a.can_review)
        self.assertTrue(il_b.can_review(a))
        self.assertFalse(mm_b.can_review(a))
        self.assertFalse(il_a.can_review(a))
        self.client.force_login(self.a)
        r = self.client.get(reverse("review_queue"))
        self.assertEqual([x.pk for x in r.context["items"]], [il_b.pk])
        self.assertEqual(r.context["pending_review_count"], 1)
        self.assertEqual(self.client.get(reverse("activity_detail", args=[mm_b.pk])).status_code, 403)
        self.client.post(reverse("activity_detail", args=[il_b.pk]), approve_data(il_b))
        il_b.refresh_from_db()
        self.assertEqual(il_b.status, Status.APPROVED)
        # mudir sahifalari yopiq
        self.assertEqual(self.client.get(reverse("teacher_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("delegation")).status_code, 403)
        # yangi ilmiy ish haqida mas'ulga xabar boradi
        from accounts.telegram import reviewers_for
        self.assertIn(self.a, reviewers_for(self._act(self.c, self.ilmiy)))
        self.assertNotIn(self.a, reviewers_for(self._act(self.c, self.mm)))

    def test_deputy_delegation(self):
        from django.utils import timezone
        from .models import Delegation
        today = timezone.localdate()
        self.client.force_login(self.mudir)
        r = self.client.post(reverse("delegation"), {"d-deputy": self.b.pk, "d-start_date": today.isoformat(),
                                                     "d-end_date": (today + timedelta(days=5)).isoformat(),
                                                     "d-reason": "Xizmat safari"})
        self.assertEqual(r.status_code, 302)
        # ustma-ust vakolat rad etiladi
        r = self.client.post(reverse("delegation"), {"d-deputy": self.c.pk, "d-start_date": today.isoformat(),
                                                     "d-end_date": today.isoformat()})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Delegation.objects.count(), 1)
        b = User.objects.get(pk=self.b.pk)
        self.assertTrue(b.is_acting_mudir and b.can_review)
        own, other = self._act(self.b, self.mm), self._act(self.c, self.mm)
        self.assertFalse(own.can_review(b))
        self.assertTrue(other.can_review(b))
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(reverse("teacher_list")).status_code, 200)
        self.assertContains(self.client.get(reverse("dashboard")), "Mudir v.b.")
        self.assertEqual(self.client.get(reverse("delegation")).status_code, 403)
        # mudir vakolatni tugatadi
        self.client.force_login(self.mudir)
        self.client.post(reverse("delegation_end", args=[Delegation.objects.get().pk]))
        b = User.objects.get(pk=self.b.pk)
        self.assertFalse(b.is_acting_mudir)
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(reverse("teacher_list")).status_code, 403)

    def test_future_delegation_not_active(self):
        from django.utils import timezone
        from .models import Delegation
        today = timezone.localdate()
        Delegation.objects.create(deputy=self.b, start_date=today + timedelta(days=3), end_date=today + timedelta(days=6))
        self.assertFalse(User.objects.get(pk=self.b.pk).is_acting_mudir)


@override_settings(MEDIA_ROOT=MEDIA)
class AnnualReportTests(TestCase):
    """Shaxsiy ish reja (Word) va yillik hisobot ZIP."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.t = User.objects.create_user("t", password="x", role=Role.PO, position=Position.DOTSENT,
                                         first_name="Dilnoza", last_name="Mirzayeva", middle_name="Ulug'bek qizi")
        cls.other = User.objects.create_user("o", password="x", role=Role.PO, position=Position.ASSISTENT)
        y1 = cls.year.start_date.year
        cat = Category.objects.get(code="IL02")
        cls.a1 = Activity.objects.create(user=cls.t, year=cls.year, category=cat, title="OAK maqola: tahlil/usul",
                                         date=date(y1, 11, 5), quantity=1, status=Status.APPROVED,
                                         file=SimpleUploadedFile("m.pdf", b"%PDF-1.4 a", content_type="application/pdf"),
                                         original_filename="m.pdf")
        co = Activity.objects.create(user=cls.other, year=cls.year, category=Category.objects.get(code="IL08"),
                                     title="Talaba bilan maqola", date=date(y1 + 1, 3, 1), quantity=1,
                                     status=Status.APPROVED,
                                     file=SimpleUploadedFile("s.pdf", b"%PDF-1.4 b", content_type="application/pdf"))
        co.co_users.set([cls.t])
        Activity.objects.create(user=cls.t, year=cls.year, category=cat, title="Kutilayotgan", date=date(y1, 12, 1),
                                quantity=1, status=Status.PENDING,
                                file=SimpleUploadedFile("p.pdf", b"x", content_type="application/pdf"))

    def _doc(self, resp):
        import io

        import docx
        d = docx.Document(io.BytesIO(b"".join(resp.streaming_content)))
        return "\n".join(p.text for p in d.paragraphs), [[c.text for c in r.cells] for t in d.tables for r in t.rows]

    def test_shir_plan_and_report(self):
        from .services import user_progress
        self.client.force_login(self.t)
        r = self.client.get(reverse("shir_my"))
        self.assertIn("Shaxsiy_ish_reja_", r["Content-Disposition"])
        text, rows = self._doc(r)
        self.assertIn("MIRZAYEVA DILNOZA ULUGʻBEK QIZI", text)
        self.assertIn("dotsent (1 meʼyor)", text)
        y1, y2 = str(self.year.start_date.year), str(self.year.end_date.year)
        oak = [row for row in rows if row[1].startswith("Respublika OAK")]
        self.assertEqual([row[2] for row in oak], [y1, y2])
        plan = next(x.plan for x in user_progress(self.t, self.year)["rows"] if x.category.code == "IL02")
        from .services import fmt_num
        self.assertEqual(fmt_num(sum(Decimal(row[3].replace(",", ".")) if row[3] != "-" else 0 for row in oak)),
                         fmt_num(plan))
        self.assertTrue(all(row[4] == "" for row in oak))  # reja varianti — «Amalda» bo'sh
        r = self.client.get(reverse("shir_my") + "?tur=hisobot")
        _, rows = self._doc(r)
        oak = [row for row in rows if row[1].startswith("Respublika OAK")]
        self.assertEqual(oak[0][4:], ["05.11", "1"])  # kutilayotgan ish hisoblanmaydi
        ustoz = [row for row in rows if row[1].startswith("\u201cUstoz") or "talaba" in row[1].lower()]
        self.assertTrue(ustoz and ustoz[0][3])        # hammualliflikdagi ish ustoz-shogirdda
        self.assertTrue(any(row[0].strip() == "Reja" and row[-1] not in ("", "0") for row in rows))

    def test_zip_contents_and_access(self):
        import io
        import zipfile
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("teacher_zip", args=[self.t.pk]))
        self.assertEqual(r.status_code, 200)
        z = zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content)))
        names = z.namelist()
        files = [n for n in names if n.startswith("Asoslar/")]
        self.assertEqual(len(files), 2)                                  # pending kirmaydi
        self.assertTrue(any(n.startswith("Asoslar/2_Ilmiy") and n.endswith(".pdf") for n in files))
        self.assertTrue(any(n.startswith("Asoslar/3_Ustoz") for n in files))
        self.assertIn("Ishlar_royxati.xlsx", names)
        self.assertTrue(any(n.startswith("Shaxsiy_ish_hisobot_") for n in names))
        self.assertEqual(z.read([n for n in files if "2_Ilmiy" in n][0]), b"%PDF-1.4 a")
        r = self.client.get(reverse("kafedra_zip"))
        z = zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content)))
        self.assertIn("Reyting.xlsx", z.namelist())
        self.assertTrue(any("Mirzayeva" in n and "/Asoslar/" in n for n in z.namelist()))
        # boshqa o'qituvchi ruxsatsiz
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("teacher_zip", args=[self.t.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("kafedra_zip")).status_code, 403)
        self.assertEqual(self.client.get(reverse("shir_of", args=[self.t.pk])).status_code, 403)


class MultiPositionAndDebtTests(TestCase):
    """Ikki lavozim (o'rindoshlik), qolgan ishlar, kirishdagi eslatma, kafedra tarkibi."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.year = AcademicYear.objects.get()
        cls.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.t = User.objects.create_user("t", password="pw-Strong-2026", role=Role.PO, position=Position.DOTSENT,
                                         first_name="Ali", last_name="Valiyev")

    def _norm(self, code, position):
        n = PlanNorm.objects.filter(year=self.year, position=position, category__code=code).first()
        return n.value if n and n.value else Decimal(0)

    def test_two_positions_plan(self):
        from accounts.models import ExtraPosition
        from .services import post_plans, scale_by_rate, user_progress
        # o'rindoshlik lavozimi bazada nima bo'lmasin — har doim asosiydan bir pog'ona past
        ExtraPosition.objects.create(user=self.t, position=Position.PROFESSOR, rate=Decimal("0.5"))
        t = User.objects.get(pk=self.t.pk)
        self.assertEqual([p for p, _, _ in t.position_parts()], [Position.DOTSENT, Position.KATTA])
        self.assertEqual(t.total_rate, Decimal("1.5"))
        self.assertIn("o'rindosh", t.position_label)
        posts = post_plans(t, self.year)
        self.assertEqual(len(posts), 2)
        rows = {r.category.code: r for r in user_progress(t, self.year)["rows"]}
        checked = 0
        for i, row in enumerate(posts[1]["rows"]):
            code = row["category"].code
            d, k = self._norm(code, Position.DOTSENT), self._norm(code, Position.KATTA)
            main = posts[0]["rows"][i]["plan"] or 0
            self.assertEqual(row["plan"], scale_by_rate(k, Decimal("0.5")) if k else None, code)
            if rows[code].plan:
                self.assertEqual(rows[code].plan, main + (row["plan"] or 0), code)  # jami = ikki reja yig'indisi
                checked += 1
        self.assertGreater(checked, 0)
        # taqsimot: avval asosiy reja to'ladi, ortig'i o'rindoshlikka
        idx, code = next((i, r["category"].code) for i, r in enumerate(posts[0]["rows"])
                         if r["plan"] and posts[1]["rows"][i]["plan"])
        cat = Category.objects.get(code=code)
        main_plan = posts[0]["rows"][idx]["plan"]
        for k in range(int(main_plan) + 1):
            Activity.objects.create(user=self.t, year=self.year, category=cat, title=f"Ish {k}",
                                    date=self.year.start_date + timedelta(days=10 + k), quantity=1,
                                    status=Status.APPROVED)
        posts = post_plans(t, self.year)
        self.assertEqual(posts[0]["rows"][idx]["done"], main_plan)
        self.assertEqual(posts[1]["rows"][idx]["done"], 1)
        # har bir shtatga alohida shaxsiy ish reja
        from . import shir
        import docx, io
        main_doc = "\n".join(p.text for p in docx.Document(io.BytesIO(shir.build(t, self.year, False, 0).read())).paragraphs)
        extra_doc = "\n".join(p.text for p in docx.Document(io.BytesIO(shir.build(t, self.year, True, 1).read())).paragraphs)
        self.assertIn("dotsent (1 meʼyor)", main_doc)
        self.assertNotIn("oʻrindoshlik", main_doc.split("ISH REJASI")[1][:200])
        self.assertIn("katta oʻqituvchi — ichki oʻrindoshlik (0,5 meʼyor)", extra_doc)
        self.assertTrue(shir.filename(t, self.year, True, 1).endswith("_orindoshlik.docx"))
        self.client.force_login(self.t)
        r = self.client.get(reverse("shir_my") + "?post=1&tur=hisobot")
        self.assertIn("_orindoshlik", r["Content-Disposition"])
        # bosh sahifa va profil — ikkala reja alohida ko'rsatiladi
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, "Ichki o'rindoshlik")
        self.client.force_login(self.mudir)
        self.assertContains(self.client.get(reverse("teacher_detail", args=[self.t.pk])), "Asosiy shtat")

    def test_admin_sets_extra_position_with_limit(self):
        from accounts.models import EmploymentType
        self.client.force_login(self.admin)
        url = reverse("user_edit", args=[self.t.pk])
        base = {"username": "t", "role": "po", "last_name": "Valiyev", "first_name": "Ali", "position": Position.DOTSENT,
                "employment_type": EmploymentType.MAIN, "rate": "1", "is_active": "on",
                "x-TOTAL_FORMS": "1", "x-INITIAL_FORMS": "0", "x-MIN_NUM_FORMS": "0", "x-MAX_NUM_FORMS": "1"}
        r = self.client.post(url, {**base, "x-0-rate": "0.75"})          # o'rindoshlik 0,5 dan oshmaydi
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.t.extra_positions.exists())
        r = self.client.post(url, {**base, "position": "", "x-0-rate": "0.5"})  # asosiy lavozimsiz bo'lmaydi
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.t.extra_positions.exists())
        # stajorning o'rindoshligi ham stajor
        r = self.client.post(url, {**base, "position": Position.STAJOR, "x-0-rate": "0.5"})
        self.assertEqual(r.status_code, 302)
        t = User.objects.get(pk=self.t.pk)
        self.assertEqual([p for p, _, _ in t.position_parts()], [Position.STAJOR, Position.STAJOR])
        t.extra_positions.all().delete()
        r = self.client.post(url, {**base, "x-0-rate": "0.5"})
        self.assertEqual(r.status_code, 302)
        e = self.t.extra_positions.get()
        self.assertEqual((e.rate, e.position), (Decimal("0.5"), Position.KATTA))
        # bo'sh qoldirilsa — o'rindoshlik qo'shilmaydi; asosiy lavozim o'zgarsa — o'rindoshlik ham
        r = self.client.post(url, {**base, "position": Position.PROFESSOR, "x-INITIAL_FORMS": "1",
                                   "x-0-id": e.pk, "x-0-rate": "0.5"})
        self.assertEqual(r.status_code, 302)
        t = User.objects.get(pk=self.t.pk)
        self.assertEqual([p for p, _, _ in t.position_parts()], [Position.PROFESSOR, Position.DOTSENT])
        # 1,25 stavka bitta lavozimda + 0,25 o'rindosh = 1,5; ortig'i rad etiladi
        r = self.client.post(url, {**base, "rate": "1.25", "x-INITIAL_FORMS": "1", "x-0-id": e.pk, "x-0-rate": "0.5"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(url, {**base, "rate": "1.25", "x-INITIAL_FORMS": "1", "x-0-id": e.pk, "x-0-rate": "0.25"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(User.objects.get(pk=self.t.pk).total_rate, Decimal("1.5"))

    def test_debts_and_login_reminder(self):
        from .control import debts
        d = debts(self.t, self.year, on=self.year.end_date)
        self.assertTrue(d["count"] > 0)
        self.assertEqual(d["late_count"], d["count"])     # yil oxirida hammasi kechikkan
        d0 = debts(self.t, self.year, on=self.year.start_date)
        self.assertEqual(d0["late_count"], 0)
        # kirgandan keyin bir marta oyna chiqadi
        r = self.client.post(reverse("login"), {"username": "t", "password": "pw-Strong-2026"}, follow=True)
        self.assertContains(r, 'id="debt-modal"')
        self.assertNotContains(self.client.get(reverse("dashboard")), 'id="debt-modal"')
        self.assertContains(self.client.get(reverse("dashboard")), "Qolgan ishlarim")

    def test_staff_export_bands(self):
        from accounts.models import EducationRecord
        from openpyxl import load_workbook
        import io
        EducationRecord.objects.create(user=self.t, level="bakalavr", institution="ADU", date=date(2010, 6, 30))
        EducationRecord.objects.create(user=self.t, level="magistr", institution="TATU", date=date(2012, 6, 30))
        self.client.force_login(self.mudir)
        r = self.client.get(reverse("staff_export"))
        ws = load_workbook(io.BytesIO(r.content)).active
        head = [c.value for c in ws[4]]
        self.assertIn("Bakalavr", head)
        self.assertIn("Magistr", head)
        self.assertIn("Mutaxassis (5 yillik oliy ma'lumot)", head)
        row = [c.value for c in ws[6]] + [c.value for c in ws[7]]
        self.assertIn("ADU", row)
        self.assertIn("TATU", row)
        self.client.force_login(self.t)
        self.assertEqual(self.client.get(reverse("staff_export")).status_code, 403)
