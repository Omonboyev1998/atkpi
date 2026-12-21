from django import forms
from django.contrib.auth.forms import SetPasswordForm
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
    """O'qituvchi o'z profilini tahrirlaydi (rol va lavozimni faqat admin o'zgartiradi)."""

    class Meta:
        model = User
        fields = [
            "last_name", "first_name", "middle_name", "gender", "birth_date", "phone", "email", "photo",
            "education_institution", "graduation_year", "specialty",
            "academic_degree", "academic_title", "science_field", "pedagogical_experience",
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
            "position", "employment_type", "rate", "hire_date", "academic_degree", "academic_title",
            "is_active",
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
