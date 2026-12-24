from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Approval, Position, Role, User

PWD = "Kafedra-2026!"


class RegistrationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("adm", password="x", role=Role.ADMIN)
        self.mudir = User.objects.create_user("mud", password="x", role=Role.MUDIR)

    def _register(self, **extra):
        data = {"last_name": "Karimova", "first_name": "Nodira", "middle_name": "Alisherovna",
                "phone": "+998901234567", "email": "n@example.com", "username": "nodira",
                "password1": PWD, "password2": PWD}
        data.update(extra)
        return self.client.post(reverse("register"), data)

    def test_register_then_approve(self):
        self.assertContains(self.client.get(reverse("login")), reverse("register"))
        r = self._register()
        self.assertRedirects(r, reverse("register_done"))
        u = User.objects.get(username="nodira")
        self.assertEqual((u.approval, u.is_active, u.role), (Approval.PENDING, False, Role.PO))
        self.assertEqual(u.position, "")
        # admin xabar oldi
        self.assertTrue(self.admin.notifications.exists())
        # tasdiqlanmaguncha kira olmaydi, aniq xabar
        r = self.client.post(reverse("login"), {"username": "nodira", "password": PWD})
        self.assertContains(r, "ko&#x27;rib chiqilmoqda")
        # noto'g'ri parolda holat oshkor qilinmaydi
        r = self.client.post(reverse("login"), {"username": "nodira", "password": "xato-parol"})
        self.assertNotContains(r, "chiqilmoqda")
        # mudir tasdiqlay olmaydi, admin tasdiqlaydi
        self.client.force_login(self.mudir)
        self.assertEqual(self.client.post(reverse("user_approve", args=[u.pk]), {}).status_code, 403)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("user_list"))
        self.assertContains(r, "Tasdiq kutayotgan arizalar")
        self.assertEqual(r.context["pending_signup_count"], 1)
        # lavozim va stajsiz tasdiqlanmaydi
        self.client.post(reverse("user_approve", args=[u.pk]), {f"a{u.pk}-rate": "1"})
        u.refresh_from_db()
        self.assertEqual(u.approval, Approval.PENDING)
        self.client.post(reverse("user_approve", args=[u.pk]), {
            f"a{u.pk}-position": Position.ASSISTENT, f"a{u.pk}-pedagogical_experience": "4", f"a{u.pk}-rate": "1"})
        u.refresh_from_db()
        self.assertEqual((u.approval, u.is_active, u.position, u.pedagogical_experience),
                         (Approval.APPROVED, True, Position.ASSISTENT, 4))
        self.assertTrue(u.notifications.exists())
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "nodira", "password": PWD})
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)

    def test_teacher_cannot_change_position_or_experience(self):
        self._register()
        u = User.objects.get(username="nodira")
        u.approval, u.is_active, u.position, u.pedagogical_experience = Approval.APPROVED, True, Position.ASSISTENT, 4
        u.save()
        self.client.force_login(u)
        self.client.post(reverse("profile_edit"), {"last_name": "Karimova", "first_name": "Nodira",
                                                   "position": Position.PROFESSOR, "pedagogical_experience": "30",
                                                   "rate": "1.5"})
        u.refresh_from_db()
        self.assertEqual((u.position, u.pedagogical_experience, str(u.rate)), (Position.ASSISTENT, 4, "1.00"))
        self.assertContains(self.client.get(reverse("profile_edit")), "Administrator belgilaydi")

    def test_reject_and_validation(self):
        self._register()
        u = User.objects.get(username="nodira")
        self.client.force_login(self.admin)
        self.client.post(reverse("user_reject", args=[u.pk]), {"reason": "Kafedra xodimi emas"})
        u.refresh_from_db()
        self.assertEqual(u.approval, Approval.REJECTED)
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "nodira", "password": PWD})
        self.assertContains(r, "Kafedra xodimi emas")
        # band login, mos kelmagan parol, bot tuzog'i
        self.assertContains(self._register(), "Bu login band")
        r = self._register(username="boshqa", password2="boshqacha-123")
        self.assertContains(r, "Parollar bir xil emas")
        r = self._register(username="bot1", website="http://spam")
        self.assertFalse(User.objects.filter(username="bot1").exists())

    @override_settings(ALLOW_REGISTRATION=False)
    def test_disabled(self):
        self.assertEqual(self.client.get(reverse("register")).status_code, 404)
        self.assertNotContains(self.client.get(reverse("login")), reverse("register"))
