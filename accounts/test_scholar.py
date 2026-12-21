from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from activities.models import AcademicYear, Activity, Category

from . import scholar
from .models import Position, Role, User

ORCID_JSON = {"group": [
    {"work-summary": [{"title": {"title": {"value": "Deep learning for cotton disease detection"}},
                       "journal-title": {"value": "Computers and Electronics in Agriculture"},
                       "publication-date": {"year": {"value": "2026"}, "month": {"value": "03"}, "day": None},
                       "external-ids": {"external-id": [{"external-id-type": "doi",
                                                         "external-id-value": "10.1016/j.compag.2026.001"}]},
                       "type": "journal-article"}]},
    {"work-summary": [{"title": {"title": {"value": "Raqamli ta'lim konferensiyasi tezisi"}}, "journal-title": None,
                       "publication-date": {"year": {"value": "2025"}}, "external-ids": {"external-id": []},
                       "type": "conference-paper"}]},
]}
SCOPUS_JSON = {"author-retrieval-response": [{"h-index": "7", "coredata": {"citation-count": "152",
                                                                            "document-count": "21"}}]}


class ScholarTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_shir", verbosity=0)
        cls.po = User.objects.create_user("po", password="x", role=Role.PO, position=Position.DOTSENT,
                                          orcid="0000-0002-1825-0097", scopus_id="57200000000")

    def test_normalize(self):
        self.assertEqual(scholar.normalize_orcid("https://orcid.org/0000-0002-1825-009x"), "0000-0002-1825-009X")
        self.assertEqual(scholar.normalize_orcid("abc"), "")

    def test_orcid_list_and_prefill(self):
        year = AcademicYear.objects.get()
        Activity.objects.create(user=self.po, year=year, category=Category.objects.get(code="IL01"),
                                title="Deep learning for cotton disease detection", date="2026-03-01")
        self.client.force_login(self.po)
        with mock.patch.object(scholar, "_get_json", return_value=ORCID_JSON) as g:
            r = self.client.get(reverse("orcid_works"))
        self.assertIn("0000-0002-1825-0097", g.call_args[0][0])
        works = r.context["works"]
        self.assertEqual(len(works), 2)
        self.assertTrue(works[0]["added"])
        self.assertEqual(works[0]["url"], "https://doi.org/10.1016/j.compag.2026.001")
        self.assertFalse(works[1]["added"])
        # prefill: konferensiya -> IL03
        r = self.client.get(works[1]["create_url"])
        form = r.context["form"]
        self.assertEqual(form.initial["title"], "Raqamli ta'lim konferensiyasi tezisi")
        self.assertEqual(form.initial["category"], Category.objects.get(code="IL03").pk)
        self.assertEqual(str(form.initial["date"]), "2025-01-01")

    def test_orcid_error_and_missing(self):
        self.client.force_login(self.po)
        with mock.patch.object(scholar, "_get_json", side_effect=scholar.ScholarError("x")):
            self.assertContains(self.client.get(reverse("orcid_works")), "olib bo")
        self.po.orcid = ""
        self.po.save()
        self.assertContains(self.client.get(reverse("orcid_works")), "Profilingizda ORCID")

    @override_settings(SCOPUS_API_KEY="k")
    def test_scopus_refresh(self):
        self.client.force_login(self.po)
        with mock.patch.object(scholar, "_get_json", return_value=SCOPUS_JSON):
            self.client.post(reverse("scopus_refresh"))
        self.po.refresh_from_db()
        self.assertEqual((self.po.h_index, self.po.scopus_citations), (7, 152))

    @override_settings(SCOPUS_API_KEY="")
    def test_scopus_without_key(self):
        self.client.force_login(self.po)
        r = self.client.post(reverse("scopus_refresh"), follow=True)
        self.assertContains(r, "sozlanmagan")

    def test_profile_orcid_validation(self):
        self.client.force_login(self.po)
        data = {"last_name": "A", "first_name": "B", "orcid": "https://orcid.org/0000-0002-1825-0097",
                "h_index": 0, "scopus_citations": 0}
        self.client.post(reverse("profile_edit"), data)
        self.po.refresh_from_db()
        self.assertEqual(self.po.orcid, "0000-0002-1825-0097")
        data["orcid"] = "noto'g'ri"
        r = self.client.post(reverse("profile_edit"), data)
        self.assertEqual(r.status_code, 200)
