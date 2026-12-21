import uuid
from datetime import date
from pathlib import Path

from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    ADMIN = "admin", "Administrator"
    MUDIR = "mudir", "Kafedra mudiri"
    PO = "po", "Professor-o'qituvchi"


class Position(models.TextChoices):
    """Lavozimlar — SHIR rejasidagi qatorlar bilan bir xil."""

    PROFESSOR = "professor", "Professor"
    DOTSENT = "dotsent", "Dotsent"
    KATTA = "katta", "Katta o'qituvchi"
    ASSISTENT = "assistent", "Assistent"
    STAJOR = "stajor", "Stajor-o'qituvchi"


class Degree(models.TextChoices):
    NONE = "", "Yo'q"
    PHD = "phd", "Falsafa doktori (PhD)"
    DSC = "dsc", "Fan doktori (DSc)"


class AcademicTitle(models.TextChoices):
    NONE = "", "Yo'q"
    DOTSENT = "dotsent", "Dotsent"
    PROFESSOR = "professor", "Professor"
    SENIOR_RESEARCHER = "kix", "Katta ilmiy xodim"


class EmploymentType(models.TextChoices):
    MAIN = "asosiy", "Asosiy shtat"
    INTERNAL = "ichki", "Ichki o'rindosh"
    EXTERNAL = "tashqi", "Tashqi o'rindosh"
    HOURLY = "soatbay", "Soatbay"


class Gender(models.TextChoices):
    MALE = "erkak", "Erkak"
    FEMALE = "ayol", "Ayol"


def user_photo_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"photos/{instance.username}.{ext}"


class User(AbstractUser):
    role = models.CharField("Rol", max_length=10, choices=Role.choices, default=Role.PO)
    middle_name = models.CharField("Otasining ismi", max_length=100, blank=True)

    # Ish joyi ma'lumotlari
    position = models.CharField("Lavozimi", max_length=20, choices=Position.choices, blank=True)
    employment_type = models.CharField(
        "Ishlash shakli", max_length=10, choices=EmploymentType.choices, default=EmploymentType.MAIN
    )
    rate = models.DecimalField("Stavka", max_digits=3, decimal_places=2, default=1)
    hire_date = models.DateField("Kafedraga ishga kirgan sana", null=True, blank=True)
    pedagogical_experience = models.PositiveSmallIntegerField("Pedagogik staji (yil)", null=True, blank=True)

    # Ilmiy daraja va unvon
    academic_degree = models.CharField("Ilmiy darajasi", max_length=5, choices=Degree.choices, blank=True)
    academic_title = models.CharField("Ilmiy unvoni", max_length=10, choices=AcademicTitle.choices, blank=True)
    science_field = models.CharField("Ixtisosligi (shifr va nomi)", max_length=255, blank=True)

    # Shaxsiy ma'lumotlar
    birth_date = models.DateField("Tug'ilgan sana", null=True, blank=True)
    gender = models.CharField("Jinsi", max_length=5, choices=Gender.choices, blank=True)
    phone = models.CharField("Telefon", max_length=30, blank=True)
    photo = models.ImageField("Rasm", upload_to=user_photo_path, blank=True)

    # Ma'lumoti
    education_institution = models.CharField("Tamomlagan OTM", max_length=255, blank=True)
    graduation_year = models.PositiveSmallIntegerField("Tamomlagan yili", null=True, blank=True)
    specialty = models.CharField("Diplom bo'yicha mutaxassisligi", max_length=255, blank=True)

    # Ilmiy profillar
    orcid = models.CharField("ORCID", max_length=40, blank=True)
    scopus_id = models.CharField("Scopus Author ID", max_length=40, blank=True)
    google_scholar = models.URLField("Google Scholar profili", blank=True)
    h_index = models.PositiveSmallIntegerField("h-indeks (Scopus)", default=0)
    scopus_citations = models.PositiveIntegerField("Iqtiboslar soni (Scopus)", default=0)

    bio = models.TextField("Qo'shimcha ma'lumot", blank=True)

    # Telegram bildirishnomalari
    telegram_chat_id = models.CharField("Telegram chat ID", max_length=32, blank=True, editable=False)
    telegram_link_token = models.CharField(max_length=64, blank=True, editable=False, db_index=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        verbose_name = "Foydalanuvchi"
        verbose_name_plural = "Foydalanuvchilar"

    def __str__(self):
        return self.full_name

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = Role.ADMIN
        if self.role == Role.ADMIN:
            # Administrator Django admin panelidan ham foydalana oladi.
            self.is_staff = True
            self.is_superuser = True
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        name = " ".join(p for p in [self.last_name, self.first_name, self.middle_name] if p)
        return name or self.username

    @property
    def short_name(self):
        if not self.last_name:
            return self.username
        initials = "".join(f"{p[0]}." for p in [self.first_name, self.middle_name] if p)
        return f"{self.last_name} {initials}".strip()

    @property
    def is_admin_role(self):
        return self.is_superuser or self.role == Role.ADMIN

    @property
    def is_mudir(self):
        return self.role == Role.MUDIR

    @property
    def is_po(self):
        return self.role == Role.PO

    @property
    def is_teacher(self):
        """Mudir ham PO ham o'z ishlarini yuklaydi va rejaga ega."""
        return self.role in (Role.MUDIR, Role.PO)

    @property
    def active_delegation(self):
        """Bugun amalda bo'lgan vakolat (PO mudir vazifasini bajaruvchi bo'lsa)."""
        if not hasattr(self, "_active_delegation"):
            self._active_delegation = None
            if self.pk and self.role == Role.PO:
                from django.utils import timezone

                today = timezone.localdate()
                self._active_delegation = self.delegations.filter(start_date__lte=today, end_date__gte=today).first()
        return self._active_delegation

    @property
    def is_acting_mudir(self):
        return self.active_delegation is not None

    @property
    def can_review(self):
        """To'liq mudir huquqlari: administrator, mudir yoki vakolat berilgan o'rinbosar."""
        return self.is_admin_role or self.is_mudir or self.is_acting_mudir

    @property
    def review_groups(self):
        """None — barcha yo'nalishlar; aks holda mas'ul bo'lgan yo'nalishlar ro'yxati."""
        if self.can_review:
            return None
        if not hasattr(self, "_review_groups"):
            self._review_groups = list(self.review_assignments.values_list("group", flat=True)) if self.pk else []
        return self._review_groups

    @property
    def is_group_reviewer(self):
        return not self.can_review and bool(self.review_groups)

    @property
    def can_review_any(self):
        return self.can_review or self.is_group_reviewer

    PROFILE_FIELDS = [
        "last_name", "first_name", "middle_name", "email", "phone", "birth_date", "position",
        "education_institution", "specialty", "hire_date", "photo",
    ]

    @property
    def profile_completeness(self):
        filled = sum(1 for f in self.PROFILE_FIELDS if getattr(self, f))
        return round(filled * 100 / len(self.PROFILE_FIELDS))


# --------------------------------------------------------------------------- shaxsiy hujjatlar

def personal_doc_path(instance, filename):
    ext = Path(filename).suffix.lower()
    return f"personal/{instance.user_id}/{uuid.uuid4().hex}{ext}"


class PersonalDocument(models.Model):
    """Barcha shaxsiy hujjat yozuvlari uchun umumiy maydonlar."""

    file = models.FileField("Hujjat nusxasi (PDF yoki rasm)", upload_to=personal_doc_path, blank=True)
    original_filename = models.CharField(max_length=255, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    @property
    def file_ext(self):
        return Path(self.file.name).suffix.lower().lstrip(".") if self.file else ""


class IdentityDocument(PersonalDocument):
    """Shaxsni tasdiqlovchi hujjat (ID karta yoki pasport) nusxasi. Faqat egasi va administrator ko'radi."""

    class DocType(models.TextChoices):
        ID_CARD = "id_karta", "ID karta"
        PASSPORT = "pasport", "Biometrik pasport"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="identity_document")
    doc_type = models.CharField("Hujjat turi", max_length=10, choices=DocType.choices, default=DocType.ID_CARD)
    issue_date = models.DateField("Berilgan sana", null=True, blank=True)
    expiry_date = models.DateField("Amal qilish muddati", null=True, blank=True)

    class Meta:
        verbose_name = "Shaxsni tasdiqlovchi hujjat"
        verbose_name_plural = "Shaxsni tasdiqlovchi hujjatlar"

    def __str__(self):
        return f"{self.user} — {self.get_doc_type_display()}"


class EducationRecord(PersonalDocument):
    """Ma'lumoti va ilmiy darajasi: bakalavr, magistr, PhD, DSc."""

    class Level(models.TextChoices):
        BACHELOR = "bakalavr", "Bakalavr"
        SPECIALIST = "mutaxassis", "Oliy ma'lumot (mutaxassis)"
        MASTER = "magistr", "Magistr"
        PHD = "phd", "Falsafa doktori (PhD)"
        DSC = "dsc", "Fan doktori (DSc)"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="education_records")
    level = models.CharField("Daraja", max_length=12, choices=Level.choices)
    institution = models.CharField("Qayerda (OTM yoki ilmiy kengash)", max_length=300)
    specialty = models.CharField("Mutaxassislik / ixtisoslik", max_length=300, blank=True)
    date = models.DateField("Qachon (diplom berilgan sana)")
    doc_number = models.CharField("Diplom raqami", max_length=60, blank=True)

    class Meta:
        ordering = ["date"]
        verbose_name = "Ma'lumoti / ilmiy darajasi"
        verbose_name_plural = "Ma'lumoti va ilmiy darajalari"

    def __str__(self):
        return f"{self.get_level_display()} — {self.institution}"


class AcademicTitleRecord(PersonalDocument):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="title_records")
    title = models.CharField("Ilmiy unvon", max_length=10,
                             choices=[c for c in AcademicTitle.choices if c[0]])
    issued_by = models.CharField("Kim tomonidan berilgan", max_length=300, default="OAK")
    date = models.DateField("Qachon berilgan")
    doc_number = models.CharField("Attestat raqami", max_length=60, blank=True)

    class Meta:
        ordering = ["date"]
        verbose_name = "Ilmiy unvon"
        verbose_name_plural = "Ilmiy unvonlar"

    def __str__(self):
        return f"{self.get_title_display()} ({self.date:%Y})"


class QualificationCourse(PersonalDocument):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="qualification_courses")
    name = models.CharField("Kurs nomi / yo'nalishi", max_length=300)
    organization = models.CharField("Qayerda o'tagan (tashkilot)", max_length=300)
    start_date = models.DateField("Boshlanish sanasi")
    end_date = models.DateField("Tugash sanasi")
    hours = models.PositiveSmallIntegerField("Hajmi (soat)", null=True, blank=True)
    certificate_number = models.CharField("Sertifikat raqami", max_length=60, blank=True)

    class Meta:
        ordering = ["-end_date"]
        verbose_name = "Malaka oshirish"
        verbose_name_plural = "Malaka oshirish kurslari"

    def __str__(self):
        return self.name


class LanguageCertificate(PersonalDocument):
    LANGUAGES = [
        ("ingliz", "Ingliz tili"), ("rus", "Rus tili"), ("nemis", "Nemis tili"), ("fransuz", "Fransuz tili"),
        ("koreys", "Koreys tili"), ("yapon", "Yapon tili"), ("xitoy", "Xitoy tili"), ("turk", "Turk tili"),
        ("arab", "Arab tili"), ("boshqa", "Boshqa til"),
    ]
    EXPIRING_DAYS = 90

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="language_certificates")
    language = models.CharField("Til", max_length=10, choices=LANGUAGES)
    certificate = models.CharField("Sertifikat turi", max_length=100,
                                   help_text="Masalan: IELTS, CEFR, TOEFL, TestDaF, TOPIK, Milliy sertifikat")
    level = models.CharField("Daraja yoki ball", max_length=30, help_text="Masalan: B2, C1, 6.5")
    issue_date = models.DateField("Qachon olingan")
    expiry_date = models.DateField("Amal qilish muddati (qachongacha)", null=True, blank=True,
                                   help_text="Muddatsiz bo'lsa bo'sh qoldiring")

    class Meta:
        ordering = ["-issue_date"]
        verbose_name = "Til sertifikati"
        verbose_name_plural = "Til sertifikatlari"

    def __str__(self):
        return f"{self.get_language_display()} — {self.certificate} {self.level}"

    @property
    def validity(self):
        """'muddatsiz' | 'amalda' | 'tugayapti' | 'tugagan'"""
        if not self.expiry_date:
            return "muddatsiz"
        today = date.today()
        if self.expiry_date < today:
            return "tugagan"
        if (self.expiry_date - today).days <= self.EXPIRING_DAYS:
            return "tugayapti"
        return "amalda"


def sync_degree_and_title(user):
    """Yuklangan diplom va attestatlarga qarab profildagi ilmiy daraja/unvonni yangilaydi."""
    changed = []
    levels = set(user.education_records.values_list("level", flat=True))
    degree = "dsc" if "dsc" in levels else ("phd" if "phd" in levels else None)
    if degree and user.academic_degree != degree:
        user.academic_degree = degree
        changed.append("academic_degree")
    latest = user.title_records.order_by("-date").first()
    if latest and user.academic_title != latest.title:
        user.academic_title = latest.title
        changed.append("academic_title")
    if changed:
        user.save(update_fields=changed)
    return changed
