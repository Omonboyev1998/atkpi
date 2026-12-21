import uuid
from pathlib import Path

from django.conf import settings
from django.db import models

from accounts.models import Position


class StoredFile(models.Model):
    """FILE_STORAGE=db bo'lganda yuklangan fayllar shu jadvalda saqlanadi (activities.storage)."""

    name = models.CharField(max_length=255, unique=True)
    content = models.BinaryField()
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Saqlangan fayl"
        verbose_name_plural = "Saqlangan fayllar"

    def __str__(self):
        return self.name


class AcademicYear(models.Model):
    name = models.CharField("O'quv yili", max_length=9, unique=True, help_text="Masalan: 2026-2027")
    start_date = models.DateField("Boshlanishi")
    end_date = models.DateField("Tugashi")
    is_current = models.BooleanField("Joriy o'quv yili", default=False)
    notes = models.TextField("Reja izohlari", blank=True, help_text="SHIR rejasidagi * va ** izohlari")

    class Meta:
        ordering = ["-start_date"]
        verbose_name = "O'quv yili"
        verbose_name_plural = "O'quv yillari"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.is_current:
            AcademicYear.objects.exclude(pk=self.pk).update(is_current=False)

    @classmethod
    def current(cls):
        return cls.objects.filter(is_current=True).first() or cls.objects.first()


class Group(models.TextChoices):
    OQUV = "oquv", "O'quv-uslubiy ishlar"
    ILMIY = "ilmiy", "Ilmiy ishlar"
    MANAVIY = "manaviy", "Ma'naviy-ma'rifiy ishlar"


class Category(models.Model):
    """Faoliyat turi — SHIR rejasidagi ustunlardan biri."""

    code = models.CharField("Kod", max_length=10, unique=True)
    group = models.CharField("Yo'nalish", max_length=10, choices=Group.choices)
    name = models.CharField("To'liq nomi", max_length=500)
    short_name = models.CharField("Qisqa nomi", max_length=150)
    unit = models.CharField("O'lchov birligi", max_length=30, default="dona")
    order = models.PositiveSmallIntegerField("Tartib", default=0)
    hint = models.TextField("Qanday hujjat yuklanadi", blank=True)
    file_required = models.BooleanField("Hujjat yuklash majburiy", default=True)
    points = models.DecimalField("KPI ball (1 birlik uchun)", max_digits=6, decimal_places=2, default=1,
                                 help_text="Reytingda: ball × tasdiqlangan miqdor")
    checklist = models.TextField("Tekshiruv ro'yxati", blank=True,
                                 help_text="Tasdiqlashdan oldin mudir belgilaydigan bandlar — har qatorda bittadan")
    is_active = models.BooleanField("Faol", default=True)

    class Meta:
        ordering = ["order", "code"]
        verbose_name = "Faoliyat turi"
        verbose_name_plural = "Faoliyat turlari"

    def __str__(self):
        return self.short_name


class PlanNorm(models.Model):
    """Lavozim bo'yicha yillik reja (SHIR rejasidagi katak)."""

    year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="norms", verbose_name="O'quv yili")
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="norms", verbose_name="Faoliyat turi")
    position = models.CharField("Lavozim", max_length=20, choices=Position.choices)
    value = models.DecimalField("Reja (son)", max_digits=8, decimal_places=2, null=True, blank=True)
    text = models.CharField("Reja (asl matn)", max_length=255, blank=True)

    class Meta:
        unique_together = ("year", "category", "position")
        verbose_name = "Reja normasi"
        verbose_name_plural = "Reja normalari"

    def __str__(self):
        return f"{self.year} · {self.get_position_display()} · {self.category}: {self.display}"

    @property
    def display(self):
        return self.text or (f"{self.value.normalize():f}" if self.value is not None else "")


class IndividualNorm(models.Model):
    """Alohida o'qituvchi uchun mudir belgilagan reja (lavozim normasi va stavka o'rniga ishlatiladi)."""

    year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="individual_norms",
                             verbose_name="O'quv yili")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="individual_norms",
                             verbose_name="O'qituvchi")
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="individual_norms",
                                 verbose_name="Faoliyat turi")
    value = models.DecimalField("Reja", max_digits=8, decimal_places=2, help_text="0 — shu tur bo'yicha reja yo'q")
    comment = models.CharField("Izoh (sabab)", max_length=255, blank=True)
    set_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="+", verbose_name="Kim belgilagan")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("year", "user", "category")
        verbose_name = "Individual reja"
        verbose_name_plural = "Individual rejalar"

    def __str__(self):
        return f"{self.user} · {self.category}: {self.value}"


class Status(models.TextChoices):
    PENDING = "pending", "Ko'rib chiqilmoqda"
    REVISION = "revision", "Tuzatishga qaytarilgan"
    APPROVED = "approved", "Tasdiqlangan"
    REJECTED = "rejected", "Rad etilgan"


def activity_file_path(instance, filename):
    ext = Path(filename).suffix.lower()
    return f"activities/{instance.user_id}/{uuid.uuid4().hex}{ext}"


class Activity(models.Model):
    """O'qituvchi bajargan ish (maqola, tadbir, sertifikat ...) va tasdiqlovchi hujjat."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activities",
                             verbose_name="O'qituvchi")
    year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="activities", verbose_name="O'quv yili")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="activities",
                                 verbose_name="Faoliyat turi")
    title = models.CharField("Nomi / mavzusi", max_length=500)
    date = models.DateField("Sana")
    quantity = models.DecimalField("Miqdori", max_digits=8, decimal_places=2, default=1,
                                   help_text="Rejaga qo'shiladigan miqdor (odatda 1)")
    source = models.CharField("Nashr / tadbir joyi", max_length=300, blank=True,
                              help_text="Jurnal, konferensiya, tashkilot yoki tadbir o'tgan joy")
    co_authors = models.CharField("Boshqa hammualliflar / ishtirokchilar", max_length=500, blank=True,
                                  help_text="Tizimda bo'lmagan hammualliflar (boshqa OTM, talabalar)")
    co_users = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="coauthored_activities",
                                      verbose_name="Kafedradagi hammualliflar",
                                      help_text="Belgilangan hamkasblar rejasiga ham bu ish yoziladi")
    link = models.URLField("Havola (DOI, URL)", blank=True)
    description = models.TextField("Qisqa tavsif", blank=True)
    file = models.FileField("Tasdiqlovchi hujjat", upload_to=activity_file_path, blank=True)
    original_filename = models.CharField(max_length=255, blank=True, editable=False)

    status = models.CharField("Holati", max_length=10, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="reviewed_activities", verbose_name="Ko'rib chiqqan")
    reviewed_at = models.DateTimeField("Ko'rib chiqilgan vaqt", null=True, blank=True)
    review_comment = models.TextField("Izoh", blank=True)
    review_checklist = models.JSONField("Belgilangan tekshiruv bandlari", default=list, blank=True)

    created_at = models.DateTimeField("Yuklangan vaqt", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "Bajarilgan ish"
        verbose_name_plural = "Bajarilgan ishlar"

    def __str__(self):
        return self.title

    def can_edit(self, user):
        """Faqat muallif, ish ko'rib chiqilayotgan yoki tuzatishga qaytarilgan bo'lsa."""
        return user.pk == self.user_id and self.status in (Status.PENDING, Status.REVISION)

    def can_delete(self, user):
        return user.pk == self.user_id and self.status != Status.APPROVED

    def is_coauthor(self, user):
        return self.pk is not None and self.co_users.filter(pk=user.pk).exists()

    def is_participant(self, user):
        return user.pk == self.user_id or self.is_coauthor(user)

    def _in_scope(self, user):
        groups = user.review_groups
        return groups is None or self.category.group in groups

    def can_view(self, user):
        return self.is_participant(user) or (user.can_review_any and self._in_scope(user))

    def can_review(self, user):
        # Hech kim o'zi muallif yoki hammuallif bo'lgan ishni tasdiqlay olmaydi — buni administrator qiladi.
        return user.can_review_any and self._in_scope(user) and (user.is_admin_role or not self.is_participant(user))

    @property
    def file_ext(self):
        return Path(self.file.name).suffix.lower().lstrip(".") if self.file else ""

    def checklist_items(self):
        from .catalog import GENERIC_CHECKLIST

        items = [x.strip() for x in (self.category.checklist or "").splitlines() if x.strip()]
        return items or list(GENERIC_CHECKLIST)


class ActivityLog(models.Model):
    """Ishlar bo'yicha barcha harakatlar tarixi (audit)."""

    class Action(models.TextChoices):
        CREATED = "created", "Yuklandi"
        UPDATED = "updated", "Tahrirlandi va qayta yuborildi"
        APPROVED = "approved", "Tasdiqlandi"
        REVISION = "revision", "Tuzatishga qaytarildi"
        REJECTED = "rejected", "Rad etildi"
        QUANTITY = "quantity", "Miqdor o'zgartirildi"
        DELETED = "deleted", "O'chirildi"

    activity = models.ForeignKey(Activity, on_delete=models.SET_NULL, null=True, blank=True, related_name="logs")
    activity_title = models.CharField(max_length=500, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="+", verbose_name="Ish egasi")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="activity_actions", verbose_name="Kim")
    action = models.CharField("Harakat", max_length=10, choices=Action.choices)
    comment = models.TextField("Izoh", blank=True)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField("Vaqt", auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Qarorlar tarixi yozuvi"
        verbose_name_plural = "Qarorlar tarixi (audit)"

    def __str__(self):
        return f"{self.get_action_display()} — {self.activity_title}"

    @classmethod
    def record(cls, activity, actor, action, comment="", **data):
        return cls.objects.create(activity=activity, activity_title=activity.title[:500], owner_id=activity.user_id,
                                  actor=actor, action=action, comment=comment, data=data)


class Checkpoint(models.Model):
    """Nazorat nuqtasi: shu sanaga qadar reja kamida target_percent foiz bajarilgan bo'lishi kerak."""

    year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="checkpoints", verbose_name="O'quv yili")
    title = models.CharField("Nomi", max_length=120, help_text="Masalan: 1-semestr yakuni")
    date = models.DateField("Sana")
    target_percent = models.PositiveSmallIntegerField("Kutilgan bajarilish, %")

    class Meta:
        ordering = ["date"]
        unique_together = ("year", "date")
        verbose_name = "Nazorat nuqtasi"
        verbose_name_plural = "Nazorat nuqtalari"

    def __str__(self):
        return f"{self.title} ({self.date:%d.%m.%Y}) — {self.target_percent}%"


class Notification(models.Model):
    """Tizim ichidagi bildirishnoma (Telegram ulanmagan foydalanuvchilar ham ko'radi)."""

    class Kind(models.TextChoices):
        INFO = "info", "Ma'lumot"
        SUCCESS = "success", "Ijobiy"
        WARNING = "warning", "Ogohlantirish"
        ERROR = "error", "Muhim"
        TASK = "task", "Topshiriq"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="+")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.INFO)
    text = models.TextField()
    url = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Bildirishnoma"
        verbose_name_plural = "Bildirishnomalar"

    def __str__(self):
        return self.text[:60]


class Task(models.Model):
    """Mudir bergan topshiriq."""

    year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="tasks", verbose_name="O'quv yili")
    title = models.CharField("Topshiriq", max_length=300)
    description = models.TextField("Batafsil", blank=True)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="tasks",
                                 verbose_name="Natija qaysi faoliyat turi sifatida yuklanadi",
                                 help_text="Tanlansa, o'qituvchi shu turdagi ishni yuklaydi va u rejaga ham yoziladi. "
                                           "Bo'sh qolsa — izoh bilan topshiriladi.")
    deadline = models.DateField("Muddat")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="created_tasks", verbose_name="Kim berdi")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["deadline", "pk"]
        verbose_name = "Topshiriq"
        verbose_name_plural = "Topshiriqlar"

    def __str__(self):
        return self.title


class TaskAssignment(models.Model):
    """Topshiriqning bitta ijrochisi va uning holati."""

    class State(models.TextChoices):
        NEW = "new", "Yangi"
        PROGRESS = "progress", "Bajarilmoqda"
        SUBMITTED = "submitted", "Tekshiruvda"
        DONE = "done", "Bajarildi"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="assignments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="task_assignments",
                             verbose_name="Ijrochi")
    state = models.CharField("Holati", max_length=10, choices=State.choices, default=State.NEW)
    activity = models.ForeignKey(Activity, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="task_assignments", verbose_name="Natija (yuklangan ish)")
    note = models.TextField("Ijrochi izohi", blank=True)
    feedback = models.TextField("Mudir izohi", blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("task", "user")
        ordering = ["task__deadline", "pk"]
        verbose_name = "Topshiriq ijrochisi"
        verbose_name_plural = "Topshiriq ijrochilari"

    def __str__(self):
        return f"{self.task} — {self.user}"

    @property
    def is_overdue(self):
        from datetime import date

        return self.state != self.State.DONE and self.task.deadline < date.today()

    @property
    def days_left(self):
        from datetime import date

        return (self.task.deadline - date.today()).days


class PeriodicReport(models.Model):
    """Dekanatga topshiriladigan davriy hisobot (mudir xulosasi bilan). PDF har safar yangidan tuziladi."""

    year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="periodic_reports")
    title = models.CharField("Nomi", max_length=200)
    start_date = models.DateField("Davr boshi")
    end_date = models.DateField("Davr oxiri")
    conclusion = models.TextField("Mudir xulosasi va takliflari", blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Davriy hisobot"
        verbose_name_plural = "Davriy hisobotlar"

    def __str__(self):
        return self.title


class TeacherNote(models.Model):
    """Mudirning o'qituvchiga izohi: tavsiya, ogohlantirish yoki minnatdorchilik."""

    class Kind(models.TextChoices):
        ADVICE = "advice", "Tavsiya"
        WARNING = "warning", "Ogohlantirish"
        PRAISE = "praise", "Minnatdorchilik"

    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notes_received")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                               related_name="notes_written")
    kind = models.CharField("Turi", max_length=10, choices=Kind.choices, default=Kind.ADVICE)
    text = models.TextField("Izoh")
    visible_to_teacher = models.BooleanField("O'qituvchiga ko'rinadi", default=True,
                                             help_text="O'chirilsa — faqat mudir va administrator uchun ichki qayd")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Mudir izohi"
        verbose_name_plural = "Mudir izohlari"

    def __str__(self):
        return f"{self.get_kind_display()}: {self.text[:40]}"


class ReviewerAssignment(models.Model):
    """Yo'nalish bo'yicha mas'ul: shu guruhdagi ishlarni ko'rib chiqadi (o'zinikini emas)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_assignments",
                             verbose_name="Mas'ul")
    group = models.CharField("Yo'nalish", max_length=10, choices=Group.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "group")]
        ordering = ["group", "user__last_name"]
        verbose_name = "Yo'nalish mas'uli"
        verbose_name_plural = "Yo'nalish mas'ullari"

    def __str__(self):
        return f"{self.user} — {self.get_group_display()}"


class Delegation(models.Model):
    """Mudir yo'qligida o'rinbosarga vakolat: shu davrda mudir huquqlari bilan ishlaydi."""

    deputy = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="delegations",
                               verbose_name="O'rinbosar")
    start_date = models.DateField("Boshlanishi")
    end_date = models.DateField("Tugashi")
    reason = models.CharField("Sababi", max_length=200, blank=True, help_text="Masalan: xizmat safari, ta'til")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]
        verbose_name = "Vakolat berish"
        verbose_name_plural = "Vakolat berishlar"

    def __str__(self):
        return f"{self.deputy} ({self.start_date:%d.%m.%Y}–{self.end_date:%d.%m.%Y})"

    @property
    def state(self):
        from django.utils import timezone
        today = timezone.localdate()
        if self.end_date < today:
            return "past"
        return "active" if self.start_date <= today else "future"
