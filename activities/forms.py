from pathlib import Path

from django import forms
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile

from accounts.forms import DATE, BootstrapMixin
from accounts.models import Role, User

from .models import AcademicYear, Activity, Category, Group

ALLOWED_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".jpg", ".jpeg", ".png", ".zip", ".rar",
}


def grouped_category_choices():
    cats = list(Category.objects.filter(is_active=True))
    choices = [("", "— Faoliyat turini tanlang —")]
    for code, label in Group.choices:
        items = [(c.pk, c.short_name) for c in cats if c.group == code]
        if items:
            choices.append((label, items))
    return choices


class ActivityForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Activity
        fields = ["category", "title", "date", "quantity", "source", "co_users", "co_authors", "link", "description",
                  "file"]
        widgets = {
            "date": DATE,
            "description": forms.Textarea(attrs={"rows": 3}),
            "title": forms.TextInput(attrs={"placeholder": "Masalan: maqola nomi, tadbir mavzusi"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        colleagues = User.objects.filter(is_active=True, role__in=[Role.MUDIR, Role.PO])
        if user is not None:
            colleagues = colleagues.exclude(pk=user.pk)
        self.fields["co_users"].queryset = colleagues.order_by("last_name", "first_name")
        self.fields["co_users"].widget = forms.CheckboxSelectMultiple()
        self.fields["co_users"].label_from_instance = lambda u: u.full_name
        self.fields["co_users"].widget.choices = self.fields["co_users"].choices
        self.fields["category"].choices = grouped_category_choices()
        self.fields["file"].help_text = (
            f"PDF, Word, Excel, rasm yoki ZIP. Hajmi {settings.MAX_UPLOAD_MB} MB gacha."
        )
        self.fields["file"].widget.attrs["accept"] = ",".join(sorted(ALLOWED_EXTENSIONS))
        self._apply_bootstrap()

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if isinstance(f, UploadedFile):
            ext = Path(f.name).suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise forms.ValidationError("Bu turdagi fayl qabul qilinmaydi. Ruxsat etilgan: "
                                            + ", ".join(sorted(e.lstrip('.') for e in ALLOWED_EXTENSIONS)))
            if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
                raise forms.ValidationError(f"Fayl hajmi {settings.MAX_UPLOAD_MB} MB dan oshmasligi kerak.")
        return f

    def clean_quantity(self):
        q = self.cleaned_data.get("quantity")
        if q is not None and q <= 0:
            raise forms.ValidationError("Miqdor musbat son bo'lishi kerak.")
        return q

    def clean(self):
        data = super().clean()
        cat = data.get("category")
        f = data.get("file")
        if cat and cat.file_required and not f:
            self.add_error("file", "Bu faoliyat turi uchun tasdiqlovchi hujjat yuklash majburiy.")
        return data


class ReviewForm(BootstrapMixin, forms.Form):
    decision = forms.ChoiceField(choices=[("approve", "Tasdiqlash"), ("revision", "Tuzatishga qaytarish"),
                                          ("reject", "Rad etish")], widget=forms.HiddenInput)
    checks = forms.MultipleChoiceField(label="Tekshiruv ro'yxati", required=False,
                                       widget=forms.CheckboxSelectMultiple)
    quantity = forms.DecimalField(label="Tasdiqlanadigan miqdor", max_digits=8, decimal_places=2, min_value=0.01,
                                  required=False)
    comment = forms.CharField(label="Izoh", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, activity=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.activity = activity
        items = activity.checklist_items() if activity else []
        self.fields["checks"].choices = [(x, x) for x in items]
        if activity is not None:
            self.fields["quantity"].initial = activity.quantity.normalize()
            self.fields["quantity"].help_text = f"O'qituvchi ko'rsatgan: {activity.quantity.normalize():f} " \
                                                f"{activity.category.unit}"
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        decision = data.get("decision")
        if decision in ("reject", "revision") and not data.get("comment", "").strip():
            self.add_error("comment", "Sababini yozing — o'qituvchi uni ko'radi va tuzatadi.")
        if decision == "approve":
            missing = [c for c, _ in self.fields["checks"].choices if c not in (data.get("checks") or [])]
            if missing:
                self.add_error("checks", "Tasdiqlash uchun barcha bandlarni tekshirib belgilang. Biror band bajarilmagan "
                                         "bo'lsa — ishni tuzatishga qaytaring.")
        return data


class PlanImportForm(BootstrapMixin, forms.Form):
    year = forms.ModelChoiceField(label="O'quv yili", queryset=AcademicYear.objects.all())
    file = forms.FileField(label="SHIR reja (Excel .xlsx)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["file"].widget.attrs["accept"] = ".xlsx"
        self._apply_bootstrap()

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Faqat .xlsx formatidagi fayl qabul qilinadi.")
        return f
