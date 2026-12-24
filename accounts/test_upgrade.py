"""Oldin kiritilgan foydalanuvchilar yangi versiyada qanday ko'rinadi."""
from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from .models import Approval, EducationRecord, Role, User


class LegacyUsersTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        self.u = User.objects.create_user(
            "eski", password="Eski-Parol-2026", role=Role.PO, position="dotsent", last_name="Eshonov",
            first_name="Bobur", education_institution="Andijon davlat universiteti", graduation_year=2008,
            specialty="Matematika", pedagogical_experience=12, rate=Decimal("1.25"))

    def test_default_approved_and_can_login(self):
        self.assertEqual(self.u.approval, Approval.APPROVED)
        r = self.client.post(reverse("login"), {"username": "eski", "password": "Eski-Parol-2026"})
        self.assertEqual(r.status_code, 302)

    def test_legacy_education_conversion(self):
        self.client.force_login(self.u)
        self.assertEqual(self.u.legacy_education, "Andijon davlat universiteti, 2008, Matematika")
        self.assertContains(self.client.get(reverse("profile_edit")), "Diplom sifatida saqlash")
        self.assertContains(self.client.get(reverse("my_documents")), "Diplom sifatida saqlash")
        r = self.client.get(reverse("doc_create", args=[self.u.pk, "talim"]) + "?eski=1")
        form = r.context["form"]
        self.assertEqual(form.initial["institution"], "Andijon davlat universiteti")
        self.assertEqual(form.initial["date"], date(2008, 6, 30))
        EducationRecord.objects.create(user=self.u, level="bakalavr", institution="Andijon davlat universiteti",
                                       specialty="Matematika", date=date(2008, 6, 30))
        self.assertEqual(User.objects.get(pk=self.u.pk).legacy_education, "")
        self.assertNotContains(self.client.get(reverse("profile_edit")), "Diplom sifatida saqlash")

    def test_admin_sees_over_limit_rate(self):
        self.u.rate = Decimal("2")
        self.u.save()
        self.client.force_login(self.admin)
        r = self.client.get(reverse("user_list"))
        self.assertContains(r, "stavka 2 &gt; 1.5")
        self.assertContains(r, "diplom kiritilmagan")
