import io
from datetime import date

import docx
from django.test import TestCase
from django.urls import reverse

from .models import EducationRecord, Objektivka, Relative, Role, User, WorkHistory
from .objektivka_docx import collect, to_cyrillic


class TranslitTests(TestCase):
    def test_rules(self):
        cases = {
            "Raxmonqulov Hamidulloh": "Рахмонқулов Ҳамидуллоҳ", "yo'q": "йўқ", "Yoʻldoshev": "Йўлдошев",
            "obyekt": "объект", "Yevropa": "Европа", "ekologiya": "экология", "Maʼlumotnoma": "Маълумотнома",
            "Gʻulomov": "Ғуломов", "Choʻlpon": "Чўлпон", "falsafa doktori (PhD)": "фалсафа доктори (PhD)",
            "Konstitutsiya": "Конституция", "SHIR": "ШИР", "MAʼLUMOT": "МАЪЛУМОТ", "2010 y. - h.v.": "2010 й. - ҳ.в.",
        }
        for src, dst in cases.items():
            self.assertEqual(to_cyrillic(src), dst, src)


class ObjektivkaTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("t", password="x", role=Role.PO, last_name="Karimov", first_name="Ali",
                                          middle_name="Valiyevich", birth_date=date(1990, 5, 1))
        self.other = User.objects.create_user("o", password="x", role=Role.PO)
        self.mudir = User.objects.create_user("m", password="x", role=Role.MUDIR)
        self.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)

    def _post(self, extra=None):
        data = {
            "current_post": "Andijon davlat texnika instituti kafedrasi o'qituvchisi", "post_since": "2015-09-01",
            "birth_place": "Andijon viloyati, Asaka tumani", "nationality": "o'zbek", "party": "yo'q",
            "education_level": "oliy", "science_branch": "", "languages": "rus, ingliz", "state_awards": "yo'q",
            "deputy": "yo'q",
            "w-TOTAL_FORMS": "2", "w-INITIAL_FORMS": "0", "w-MIN_NUM_FORMS": "0", "w-MAX_NUM_FORMS": "1000",
            "w-0-start_year": "2008", "w-0-end_year": "2012", "w-0-text": "ADU talabasi",
            "w-1-start_year": "2015", "w-1-end_year": "", "w-1-text": "AndDTI o'qituvchisi",
            "r-TOTAL_FORMS": "2", "r-INITIAL_FORMS": "0", "r-MIN_NUM_FORMS": "0", "r-MAX_NUM_FORMS": "1000",
            "r-0-kinship": "onasi", "r-0-full_name": "Karimova Oysha Salimovna", "r-0-birth_year": "1965",
            "r-0-birth_place": "Andijon shahri", "r-0-workplace": "Pensiyada (maktab o'qituvchisi)",
            "r-0-residence": "Andijon viloyati, Asaka tumani, Navbahor MFY, 5-uy",
            "r-1-kinship": "otasi", "r-1-full_name": "Karimov Vali", "r-1-birth_year": "1960",
            "r-1-birth_place": "Andijon shahri", "r-1-workplace": "muhandis", "r-1-death_year": "2019",
        }
        data.update(extra or {})
        return self.client.post(reverse("objektivka"), data)

    def test_save_and_download(self):
        self.client.force_login(self.u)
        self.assertEqual(self.client.get(reverse("objektivka")).status_code, 200)
        r = self._post({"after": "kirill"})
        self.assertRedirects(r, reverse("objektivka") + "?download=kirill")
        self.assertEqual(WorkHistory.objects.filter(user=self.u).count(), 2)
        self.assertEqual(Relative.objects.filter(user=self.u).count(), 2)
        EducationRecord.objects.create(user=self.u, level="bakalavr", institution="Andijon davlat universiteti",
                                       specialty="matematika", date=date(2012, 6, 30))
        data, missing = collect(self.u)
        self.assertEqual(missing, [])
        self.assertEqual([r[0] for r in data["relatives"]], ["Otasi", "Onasi"])  # ota birinchi
        self.assertIn("2019 yilda vafot etgan (muhandis)", data["relatives"][0][3])
        self.assertEqual(data["work"][1][0], "2015 y. - h.v.")
        r = self.client.get(reverse("objektivka_download"))
        self.assertIn("Каримов Али Валиевич.docx", r["Content-Disposition"].encode().decode("unicode_escape")
                      if "utf-8''" not in r["Content-Disposition"] else __import__("urllib.parse").parse.unquote(r["Content-Disposition"]))
        d = docx.Document(io.BytesIO(b"".join(r.streaming_content)))
        text = "\n".join(p.text for p in d.paragraphs)
        self.assertIn("МАЪЛУМОТНОМА", text)
        self.assertIn("2015 йил 01 сентябрдан:", "\n".join(c.text for t in d.tables for row in t.rows for c in row.cells))
        r = self.client.get(reverse("objektivka_download") + "?alifbo=lotin")
        d = docx.Document(io.BytesIO(b"".join(r.streaming_content)))
        cells = "\n".join(c.text for t in d.tables for row in t.rows for c in row.cells)
        self.assertIn("Karimova Oysha Salimovna", cells)

    def test_relative_requires_residence_unless_deceased(self):
        self.client.force_login(self.u)
        r = self._post({"r-0-residence": ""})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Relative.objects.exists())

    def test_access(self):
        Objektivka.objects.create(user=self.u)
        for viewer, code in [(self.other, 403), (self.mudir, 403), (self.admin, 200)]:
            self.client.force_login(viewer)
            self.assertEqual(self.client.get(reverse("objektivka_of", args=[self.u.pk])).status_code, code)
            self.assertEqual(self.client.get(reverse("objektivka_download_of", args=[self.u.pk])).status_code, code)

    def test_delete_rows(self):
        self.client.force_login(self.u)
        self._post()
        w = WorkHistory.objects.filter(user=self.u).order_by("start_year")
        rel = sorted(Relative.objects.filter(user=self.u), key=lambda x: x.sort_key)
        self._post({"w-INITIAL_FORMS": "2", "w-0-id": w[0].pk, "w-1-id": w[1].pk, "w-0-DELETE": "on",
                    "r-INITIAL_FORMS": "2", "r-0-id": rel[1].pk, "r-1-id": rel[0].pk, "r-1-DELETE": "on"})
        self.assertEqual(WorkHistory.objects.filter(user=self.u).count(), 1)
        self.assertEqual(list(Relative.objects.filter(user=self.u).values_list("kinship", flat=True)), ["onasi"])
