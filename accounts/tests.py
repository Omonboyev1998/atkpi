import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import EducationRecord, IdentityDocument, LanguageCertificate, Position, Role, User

MEDIA = tempfile.mkdtemp()


def pdf(name="d.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 doc", content_type="application/pdf")


@override_settings(MEDIA_ROOT=MEDIA)
class DocumentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        cls.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR, position=Position.DOTSENT)
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT)
        cls.po2 = User.objects.create_user("po2", password="x", role=Role.PO, position=Position.KATTA)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_add_phd_diploma_updates_degree(self):
        self.client.force_login(self.po)
        r = self.client.post(reverse("doc_create", args=[self.po.pk, "talim"]), {
            "level": "phd", "institution": "ADTI ilmiy kengashi", "specialty": "05.01.04",
            "date": "2024-06-15", "doc_number": "PhD-123", "file": pdf("phd.pdf"),
        })
        self.assertEqual(r.status_code, 302)
        rec = EducationRecord.objects.get()
        self.assertEqual(rec.original_filename, "phd.pdf")
        self.po.refresh_from_db()
        self.assertEqual(self.po.academic_degree, "phd")
        # mudir hujjatni ko'ra oladi, boshqa PO ko'ra olmaydi
        self.client.force_login(self.mudir)
        self.assertEqual(self.client.get(reverse("doc_file", args=["talim", rec.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("documents_of", args=[self.po.pk])).status_code, 200)
        self.client.force_login(self.po2)
        self.assertEqual(self.client.get(reverse("doc_file", args=["talim", rec.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("documents_of", args=[self.po.pk])).status_code, 403)

    def test_mudir_cannot_edit_others_docs(self):
        self.client.force_login(self.mudir)
        r = self.client.post(reverse("doc_create", args=[self.po.pk, "malaka"]), {
            "name": "Kurs", "organization": "X", "start_date": "2025-01-01", "end_date": "2025-02-01"})
        self.assertEqual(r.status_code, 403)

    def test_admin_can_add_for_user(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("doc_create", args=[self.po.pk, "malaka"]), {
            "name": "Pedagogik mahorat", "organization": "Bosh ilmiy-metodik markaz",
            "start_date": "2025-01-10", "end_date": "2025-02-10", "hours": "144"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.po.qualification_courses.count(), 1)

    def test_dates_validated(self):
        self.client.force_login(self.po)
        r = self.client.post(reverse("doc_create", args=[self.po.pk, "malaka"]), {
            "name": "Kurs", "organization": "X", "start_date": "2025-03-01", "end_date": "2025-02-01"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.po.qualification_courses.exists())

    def test_bad_file_type(self):
        self.client.force_login(self.po)
        r = self.client.post(reverse("doc_create", args=[self.po.pk, "til"]), {
            "language": "ingliz", "certificate": "IELTS", "level": "6.5", "issue_date": "2025-05-01",
            "file": SimpleUploadedFile("x.docx", b"PK")})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(LanguageCertificate.objects.exists())

    def test_identity_private_from_mudir(self):
        self.client.force_login(self.po)
        r = self.client.post(reverse("identity_edit", args=[self.po.pk]), {
            "doc_type": "id_karta", "issue_date": "2022-01-01", "expiry_date": "2032-01-01", "file": pdf("id.pdf")})
        self.assertEqual(r.status_code, 302)
        doc = IdentityDocument.objects.get()
        self.assertEqual(self.client.get(reverse("doc_file", args=["shaxs", doc.pk])).status_code, 200)
        self.client.force_login(self.mudir)
        self.assertEqual(self.client.get(reverse("doc_file", args=["shaxs", doc.pk])).status_code, 403)
        r = self.client.get(reverse("documents_of", args=[self.po.pk]))
        self.assertNotContains(r, "Shaxsni tasdiqlovchi hujjat")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("doc_file", args=["shaxs", doc.pk])).status_code, 200)

    def test_language_validity_and_dashboard_alert(self):
        today = date.today()
        c = LanguageCertificate.objects.create(user=self.po, language="ingliz", certificate="IELTS", level="6.5",
                                               issue_date=today - timedelta(days=700),
                                               expiry_date=today + timedelta(days=20))
        self.assertEqual(c.validity, "tugayapti")
        c.expiry_date = today - timedelta(days=1)
        self.assertEqual(c.validity, "tugagan")
        c.expiry_date = None
        self.assertEqual(c.validity, "muddatsiz")
        c.expiry_date = today + timedelta(days=10)
        c.save()
        self.client.force_login(self.po)
        self.assertContains(self.client.get(reverse("dashboard")), "Til sertifikati muddati")

    def test_delete(self):
        rec = EducationRecord.objects.create(user=self.po, level="bakalavr", institution="ADTI", date=date(2015, 6, 1))
        self.client.force_login(self.po2)
        self.assertEqual(self.client.post(reverse("doc_delete", args=[self.po.pk, "talim", rec.pk])).status_code, 403)
        self.client.force_login(self.po)
        self.client.post(reverse("doc_delete", args=[self.po.pk, "talim", rec.pk]))
        self.assertFalse(EducationRecord.objects.exists())

    def test_pages_render(self):
        EducationRecord.objects.create(user=self.po, level="magistr", institution="ADTI", date=date(2017, 6, 1))
        self.client.force_login(self.po)
        for url in [reverse("my_documents"), reverse("doc_create", args=[self.po.pk, "til"]),
                    reverse("identity_edit", args=[self.po.pk]), reverse("teacher_detail", args=[self.po.pk])]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(reverse("doc_create", args=[self.po.pk, "nomalum"])).status_code, 404)


class ImportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        User.objects.create_user("band.login", password="x", role=Role.PO)

    def _xlsx(self, rows):
        from io import BytesIO
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["Familiya*", "Ism*", "Otasining ismi", "Lavozim*", "Rol", "Stavka", "Ilmiy daraja",
                   "Ilmiy unvon", "Telefon", "Email", "Login", "Parol"])
        for r in rows:
            ws.append(r)
        buf = BytesIO()
        wb.save(buf)
        return SimpleUploadedFile("t.xlsx", buf.getvalue())

    def test_template_and_import(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("user_import_template"))
        self.assertEqual(r.status_code, 200)
        f = self._xlsx([
            ["Gʻulomov", "Oybek", "Ergashevich", "Dotsent", "", "0,5", "PhD", "Dotsent", "", "", "", ""],
            ["Aliyeva", "Dilnoza", "", "Katta o‘qituvchi", "Kafedra mudiri", 1, "", "", "", "", "", "Kuchli-parol-2026"],
            ["Xato", "", "", "Professor", "", "", "", "", "", "", "", ""],          # ism yo'q
            ["Noma'lum", "Lavozim", "", "Laborant", "", "", "", "", "", "", "", ""],  # lavozim noto'g'ri
            ["Band", "Login", "", "Assistent", "", "", "", "", "", "", "band.login", ""],
            [None, None, None, None, None, None, None, None, None, None, None, None],  # bo'sh qator
        ])
        r = self.client.post(reverse("user_import"), {"file": f})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Cache-Control"], "no-store")
        res = r.context["results"]
        self.assertEqual([x["ok"] for x in res], [True, True, False, False, False])
        u = User.objects.get(username="gulomov.o")
        self.assertEqual(u.last_name, "Gʻulomov")  # imlo o'zgarmaydi
        self.assertEqual((u.position, u.role, str(u.rate), u.academic_degree, u.academic_title),
                         ("dotsent", "po", "0.50", "phd", "dotsent"))
        self.assertTrue(u.check_password(res[0]["password"]))
        m = User.objects.get(username="aliyeva.d")
        self.assertEqual(m.role, "mudir")
        self.assertTrue(m.check_password("Kuchli-parol-2026"))
        self.assertEqual(res[1]["password"], "")  # fayldagi parol ko'rsatilmaydi
        self.assertIn("band", res[4]["message"])

    def test_wrong_file(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("user_import"), {"file": SimpleUploadedFile("t.xlsx", b"not excel")})
        self.assertContains(r, "Faylni o")
        po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.ASSISTENT)
        self.client.force_login(po)
        self.assertEqual(self.client.get(reverse("user_import")).status_code, 403)
