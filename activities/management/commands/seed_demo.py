"""Sinov uchun namunaviy foydalanuvchilar va ishlar yaratadi (faqat lokal ishlab chiqish uchun!)."""
import random
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import Position, Role, User
from activities.models import AcademicYear, Activity, Category, Status

DEMO_USERS = [
    ("admin", Role.ADMIN, "Administrator", "Tizim", "", ""),
    ("mudir", Role.MUDIR, "Karimov", "Akmal", "Rustamovich", Position.DOTSENT),
    ("po1", Role.PO, "Aliyeva", "Dilnoza", "Shavkatovna", Position.KATTA),
    ("po2", Role.PO, "Tursunov", "Bekzod", "Olimovich", Position.ASSISTENT),
    ("po3", Role.PO, "Rahimov", "Sardor", "Anvarovich", Position.PROFESSOR),
]


class Command(BaseCommand):
    help = "Namunaviy foydalanuvchilar (admin, mudir, po1..po3) va ishlar yaratadi."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Barcha demo foydalanuvchilar uchun parol")

    def handle(self, *args, **opts):
        year = AcademicYear.current()
        if not year:
            raise CommandError("Avval `python manage.py seed_shir` buyrug'ini ishga tushiring.")
        for username, role, last, first, middle, pos in DEMO_USERS:
            u, created = User.objects.get_or_create(username=username, defaults=dict(
                role=role, last_name=last, first_name=first, middle_name=middle, position=pos))
            if created:
                u.set_password(opts["password"])
                u.save()
        rnd = random.Random(42)
        cats = list(Category.objects.all())
        mudir = User.objects.get(username="mudir")
        today = timezone.localdate()
        for u in User.objects.filter(username__in=["mudir", "po1", "po2", "po3"]):
            if u.activities.exists():
                continue
            for i in range(rnd.randint(6, 12)):
                cat = rnd.choice(cats)
                status = rnd.choice([Status.APPROVED, Status.APPROVED, Status.PENDING, Status.REJECTED])
                Activity.objects.create(
                    user=u, year=year, category=cat, title=f"{cat.short_name} — namuna #{i + 1}",
                    date=today - timedelta(days=rnd.randint(1, 100)), quantity=1, source="Namunaviy ma'lumot",
                    status=status, reviewed_by=None if status == Status.PENDING else mudir,
                    reviewed_at=None if status == Status.PENDING else timezone.now(),
                    review_comment="Hujjat to'liq emas" if status == Status.REJECTED else "",
                )
        self.stdout.write(self.style.SUCCESS("Demo ma'lumotlar yaratildi: admin, mudir, po1, po2, po3."))
