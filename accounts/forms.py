from django import forms
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password

from .models import User


class BootstrapMixin:
    """Form maydonlariga FlyonUI klasslarini qo'shadi (nomi tarixiy sabablarga ko'ra qolgan)."""

    def _apply_bootstrap(self):
        for field in self.fields.values():
            w = field.widget
            if isinstance(w, forms.CheckboxSelectMultiple):
                css = "checkbox checkbox-primary checkbox-sm"
            elif isinstance(w, forms.CheckboxInput):
                css = "checkbox checkbox-primary"
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                css = "select"
            elif isinstance(w, forms.Textarea):
                css = "textarea"
            else:
                css = "input"
            w.attrs["class"] = (w.attrs.get("class", "") + " " + css).strip()

    def is_valid(self):
        valid = super().is_valid()
        # Xatoli maydonlar FlyonUI'da qizil chegara bilan ko'rsatiladi.
        for name in self.errors:
            if name in self.fields:
                w = self.fields[name].widget
                if "is-invalid" not in w.attrs.get("class", ""):
                    w.attrs["class"] = (w.attrs.get("class", "") + " is-invalid").strip()
        return valid


DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")

# Django'ning standart foydalanuvchi maydonlari uchun o'zbekcha nomlar
UZ_LABELS = {"last_name": "Familiya", "first_name": "Ism", "email": "E-pochta", "username": "Login",
             "is_active": "Faol"}


class ProfileForm(BootstrapMixin, forms.ModelForm):
    """O'qituvchi o'z profilini tahrirlaydi. Rol, lavozim, stavka va ish stajini faqat administrator belgilaydi."""

    class Meta:
        model = User
        fields = [
            "last_name", "first_name", "middle_name", "gender", "birth_date", "phone", "email", "photo",
            "academic_degree", "academic_title", "science_field",
            "orcid", "scopus_id", "google_scholar", "h_index", "scopus_citations", "bio",
        ]
        widgets = {"birth_date": DATE, "bio": forms.Textarea(attrs={"rows": 3})}
        labels = UZ_LABELS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("last_name", "first_name"):
            self.fields[f].required = True
        self.fields["orcid"].help_text = "Masalan: 0000-0002-1825-0097 (havola ham qabul qilinadi)"
        self._apply_bootstrap()

    def clean_orcid(self):
        from .scholar import normalize_orcid

        raw = (self.cleaned_data.get("orcid") or "").strip()
        if not raw:
            return ""
        value = normalize_orcid(raw)
        if not value:
            raise forms.ValidationError("ORCID ID 0000-0000-0000-0000 ko'rinishida bo'lishi kerak.")
        return value


class UserAdminForm(BootstrapMixin, forms.ModelForm):
    """Administrator foydalanuvchi yaratadi yoki tahrirlaydi."""

    password = forms.CharField(
        label="Parol", widget=forms.PasswordInput(render_value=False), required=False,
        help_text="Yangi foydalanuvchi uchun majburiy. Tahrirlashda bo'sh qoldirilsa parol o'zgarmaydi.",
    )

    class Meta:
        model = User
        fields = [
            "username", "role", "last_name", "first_name", "middle_name", "email", "phone",
            "position", "employment_type", "rate", "hire_date", "pedagogical_experience",
            "academic_degree", "academic_title", "is_active",
        ]
        widgets = {"hire_date": DATE}
        labels = UZ_LABELS
        help_texts = {"username": "Tizimga kirish uchun login (lotin harflari, raqamlar).",
                      "is_active": "O'chirilsa foydalanuvchi tizimga kira olmaydi."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("last_name", "first_name"):
            self.fields[f].required = True
        if not self.instance.pk:
            self.fields["password"].required = True
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        role = data.get("role")
        if role in ("mudir", "po") and not data.get("position"):
            self.add_error("position", "Mudir va professor-o'qituvchi uchun lavozim majburiy (reja shunga qarab hisoblanadi).")
        pwd = data.get("password")
        if pwd:
            validate_password(pwd, self.instance)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        pwd = self.cleaned_data.get("password")
        if pwd:
            user.set_password(pwd)
        if user.role != "admin" and user.is_superuser:
            # Rol pasaytirilsa admin huquqlari ham olinadi.
            user.is_superuser = False
            user.is_staff = False
        if commit:
            user.save()
        return user


class AdminSetPasswordForm(BootstrapMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


# --------------------------------------------------------------------------- o'zi ro'yxatdan o'tish

class RegistrationForm(BootstrapMixin, forms.ModelForm):
    """O'qituvchi o'zi ro'yxatdan o'tadi; hisob administrator tasdiqlaguncha faol emas.
    Lavozim, stavka va ish staji bu yerda so'ralmaydi — ularni administrator belgilaydi."""

    password1 = forms.CharField(label="Parol", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                                help_text="Kamida 8 belgi; faqat raqamlardan iborat bo'lmasin.")
    password2 = forms.CharField(label="Parolni takrorlang",
                                widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    class Meta:
        model = User
        fields = ["last_name", "first_name", "middle_name", "phone", "email", "username"]
        labels = UZ_LABELS
        help_texts = {"username": "Tizimga kirish uchun: lotin harflari, raqamlar va . _ - belgilari."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("last_name", "first_name", "middle_name", "phone"):
            self.fields[f].required = True
        self.fields["phone"].widget.attrs["placeholder"] = "+998 90 123 45 67"
        self.fields["username"].widget.attrs["autocomplete"] = "username"
        self._apply_bootstrap()

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Bu login band. Boshqasini tanlang.")
        return username

    def clean(self):
        data = super().clean()
        if data.get("website"):  # bot tuzog'i — odam bu maydonni ko'rmaydi
            raise forms.ValidationError("So'rov qabul qilinmadi.")
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Parollar bir xil emas.")
        elif p1:
            probe = User(username=data.get("username") or "", first_name=data.get("first_name") or "",
                         last_name=data.get("last_name") or "", email=data.get("email") or "")
            try:
                validate_password(p1, probe)
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return data

    def save(self, commit=True):
        from .models import Approval, Role

        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        user.role = Role.PO
        user.is_active = False
        user.approval = Approval.PENDING
        if commit:
            user.save()
        return user


class ApproveForm(BootstrapMixin, forms.ModelForm):
    """Administrator arizani tasdiqlaydi: lavozim va ish stajini belgilaydi."""

    class Meta:
        model = User
        fields = ["position", "pedagogical_experience", "rate"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["position"].required = True
        self.fields["position"].choices = [("", "Tanlang")] + [c for c in self.fields["position"].choices if c[0]]
        self.fields["pedagogical_experience"].required = True
        self.fields["pedagogical_experience"].label = "Ish staji (yil)"
        self._apply_bootstrap()


class LoginForm(AuthenticationForm):
    """Tasdiqlanmagan yoki rad etilgan hisob uchun aniq xabar beradi."""

    def clean(self):
        try:
            return super().clean()
        except forms.ValidationError:
            from .models import Approval

            username, password = self.cleaned_data.get("username"), self.cleaned_data.get("password")
            user = User.objects.filter(username=username).first() if username else None
            if user and password and user.check_password(password):
                if user.approval == Approval.PENDING:
                    raise forms.ValidationError(
                        "Arizangiz administrator tomonidan ko'rib chiqilmoqda. Tasdiqlangach kira olasiz.",
                        code="pending")
                if user.approval == Approval.REJECTED:
                    reason = f" Sabab: {user.rejection_reason}" if user.rejection_reason else ""
                    raise forms.ValidationError(f"Arizangiz rad etilgan.{reason}", code="rejected")
            raise


# --------------------------------------------------------------------------- qo'shimcha lavozim (o'rindoshlik)

class ExtraPositionForm(BootstrapMixin, forms.ModelForm):
    """Ichki o'rindoshlik: faqat stavka kiritiladi, lavozim asosiydan bir pog'ona past (avtomatik)."""

    class Meta:
        from .models import ExtraPosition
        model = ExtraPosition
        fields = ["rate"]
        labels = {"rate": "O'rindoshlik stavkasi"}

    def __init__(self, *args, **kwargs):
        from django.conf import settings
        super().__init__(*args, **kwargs)
        mx = settings.MAX_EXTRA_RATE
        self.fields["rate"].widget = forms.NumberInput(attrs={"step": "0.25", "min": "0.25", "max": str(mx),
                                                              "placeholder": "masalan 0,5"})
        if not self.instance.pk:
            self.initial["rate"] = None
        self._apply_bootstrap()

    def clean_rate(self):
        from decimal import Decimal

        from django.conf import settings
        rate = self.cleaned_data["rate"]
        mx = Decimal(str(settings.MAX_EXTRA_RATE))
        if rate is None or rate <= 0 or rate > mx:
            raise forms.ValidationError(f"O'rindoshlik stavkasi 0 dan katta va {mx.normalize():f} dan oshmasligi kerak.")
        return rate


def extra_position_formset():
    from django.forms import inlineformset_factory

    from .models import ExtraPosition
    return inlineformset_factory(User, ExtraPosition, form=ExtraPositionForm, extra=1, max_num=1,
                                 can_delete=True)


def extra_rank_error(form, formset):
    """O'rindoshlik bor, lekin asosiy lavozimdan past pog'ona yo'q (stajor) yoki lavozim tanlanmagan."""
    from .models import lower_rank
    has = any(f.cleaned_data and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("rate")
              for f in formset.forms)
    if has and not lower_rank(form.cleaned_data.get("position")):
        return ("O'rindoshlik lavozimi asosiydan bir pog'ona past bo'ladi — asosiy lavozimni tanlang "
                "(stajor-o'qituvchi uchun o'rindoshlik yo'q).")
    return None


def check_total_rate(form, formset):
    """Jami stavka chegarasi (odatda 1,5). Xato bo'lsa — matn, aks holda None."""
    from decimal import Decimal

    from django.conf import settings
    total = form.cleaned_data.get("rate") or Decimal(0)
    for f in formset.forms:
        if f.cleaned_data and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("rate"):
            total += f.cleaned_data.get("rate") or 0
    limit = Decimal(str(settings.MAX_TOTAL_RATE))
    if total > limit:
        return f"Jami stavka {total.normalize():f} — ruxsat etilgan chegaradan ({limit.normalize():f}) oshib ketdi."
    return None
