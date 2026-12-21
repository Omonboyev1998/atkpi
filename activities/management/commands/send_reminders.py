"""Avtomatik eslatmalar: orqada qolayotganlar, tugayotgan til sertifikatlari, muddati yaqin topshiriqlar.

Haftada bir marta ishga tushirish tavsiya etiladi (masalan, server cron'i yoki Render Cron Job orqali):
    python manage.py send_reminders
"""
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.urls import reverse

from accounts.models import LanguageCertificate
from activities.control import default_reminder, laggards
from activities.models import AcademicYear, Notification
from activities.notify import push
from activities.services import teachers_queryset


class Command(BaseCommand):
    help = "Orqada qolayotganlar va tugayotgan sertifikatlar bo'yicha eslatma yuboradi."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Yubormasdan, kimga yuborilishini ko'rsatish")

    def handle(self, *args, **opts):
        year = AcademicYear.current()
        dry = opts["dry_run"]
        sent = 0
        if year:
            _, rows = laggards(year)
            for r in rows:
                if r["status"] != "behind":
                    continue
                self.stdout.write(f"Orqada: {r['user'].short_name} ({r['overall']}% / {r['expected']}%)")
                if not dry:
                    push([r["user"]], default_reminder(r), reverse("dashboard"), Notification.Kind.WARNING)
                sent += 1
        soon = date.today() + timedelta(days=30)
        for c in LanguageCertificate.objects.filter(user__in=teachers_queryset(), expiry_date__lte=soon,
                                                    expiry_date__gte=date.today()).select_related("user"):
            text = (f"Til sertifikatingiz muddati tugayapti: {c.get_language_display()} {c.certificate} {c.level} — "
                    f"{c.expiry_date:%d.%m.%Y} gacha. Yangilangan sertifikatni «Hujjatlarim» bo'limiga yuklang.")
            self.stdout.write(f"Sertifikat: {c.user.short_name} — {c.expiry_date}")
            if not dry:
                push([c.user], text, reverse("my_documents"), Notification.Kind.WARNING)
            sent += 1
        from activities.models import TaskAssignment
        for a in TaskAssignment.objects.filter(state__in=["new", "progress"], task__deadline__lte=date.today()
                                               + timedelta(days=2)).select_related("task", "user"):
            when = "muddati o'tgan" if a.task.deadline < date.today() else f"muddat {a.task.deadline:%d.%m.%Y}"
            self.stdout.write(f"Topshiriq: {a.user.short_name} — {a.task.title} ({when})")
            if not dry:
                push([a.user], f"Topshiriq eslatmasi: «{a.task.title}» — {when}.", reverse("my_tasks"),
                     Notification.Kind.TASK)
            sent += 1
        self.stdout.write(self.style.SUCCESS(f"{'Yuboriladigan' if dry else 'Yuborilgan'} eslatmalar: {sent}"))
