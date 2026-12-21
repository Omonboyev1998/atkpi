"""Ma'lumotnoma (obyektivka): ma'lumotlarni kiritish va namunaga mos Word faylini yuklab olish.

Qarindoshlar haqidagi ma'lumotlarni faqat egasi va administrator (kadrlar) ko'radi.
"""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.forms import inlineformset_factory
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import DATE, BootstrapMixin
from .models import Objektivka, Relative, User, WorkHistory
from .objektivka_docx import build_docx, collect, filename

CURRENT_YEAR_HINT = "Masalan: 2015"


class ObjektivkaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Objektivka
        fields = ["current_post", "post_since", "birth_place", "nationality", "party", "education_level",
                  "science_branch", "languages", "state_awards", "deputy"]
        widgets = {"post_since": DATE, "current_post": forms.Textarea(attrs={"rows": 2})}

    PLACEHOLDERS = {
        "current_post": "Andijon davlat texnika instituti Axborot texnologiyalari kafedrasi dotsenti",
        "birth_place": "Andijon viloyati, Asaka tumani", "nationality": "o'zbek", "party": "yo'q",
        "science_branch": "texnika fanlari", "languages": "rus, ingliz", "state_awards": "yo'q", "deputy": "yo'q",
    }
    LABELS = {"current_post": "Ish joyi va lavozimi", "post_since": "Shu lavozimda qachondan",
              "science_branch": "Ilmiy daraja sohasi", "languages": "Chet tillari",
              "deputy": "Deputatlik / saylangan organlar"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault("placeholder", self.PLACEHOLDERS.get(name, ""))
            field.label = self.LABELS.get(name, field.label)
        self.fields["current_post"].widget.attrs["rows"] = 2
        self._apply_bootstrap()


class WorkForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = WorkHistory
        fields = ["start_year", "end_year", "text"]
        widgets = {"start_year": forms.NumberInput(attrs={"min": 1950, "max": 2100, "placeholder": "2015"}),
                   "end_year": forms.NumberInput(attrs={"min": 1950, "max": 2100, "placeholder": "h.v."}),
                   "text": forms.TextInput(attrs={"placeholder": "… universiteti … kafedrasi o'qituvchisi"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        a, b = data.get("start_year"), data.get("end_year")
        if a and b and b < a:
            self.add_error("end_year", "Tugagan yil boshlangan yildan oldin bo'lmasin.")
        return data


class RelativeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Relative
        fields = ["kinship", "full_name", "maiden_name", "birth_year", "birth_place", "workplace", "residence",
                  "death_year"]
        widgets = {"birth_year": forms.NumberInput(attrs={"min": 1900, "max": 2100, "placeholder": "1965"}),
                   "death_year": forms.NumberInput(attrs={"min": 1900, "max": 2100, "placeholder": "—"}),
                   "full_name": forms.TextInput(attrs={"placeholder": "Karimov Vali Salimovich"}),
                   "maiden_name": forms.TextInput(attrs={"placeholder": "ayollar uchun"}),
                   "birth_place": forms.TextInput(attrs={"placeholder": "Farg'ona viloyati, Qo'qon shahri"}),
                   "workplace": forms.TextInput(attrs={"placeholder": "50-maktab o'qituvchisi  ·  Pensiyada (… o'qituvchisi)"}),
                   "residence": forms.TextInput(attrs={"placeholder": "Andijon viloyati, Asaka tumani, … MFY, 5-uy"})}

    LABELS = {"full_name": "F.I.Sh.", "maiden_name": "Qizlik familiyasi", "birth_year": "Tug'ilgan yili",
              "workplace": "Ish joyi va lavozimi", "death_year": "Vafot etgan yili"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label in self.LABELS.items():
            self.fields[name].label = label
        self.fields["kinship"].choices = [("", "Tanlang")] + list(Relative.Kinship.choices)
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        if not data.get("death_year") and not data.get("residence") and not self.errors.get("residence"):
            self.add_error("residence", "Turar joyini to'liq yozing.")
        if data.get("death_year") and data.get("birth_year") and data["death_year"] < data["birth_year"]:
            self.add_error("death_year", "Vafot etgan yil tug'ilgan yildan oldin bo'lmasin.")
        return data


WorkFormSet = inlineformset_factory(User, WorkHistory, form=WorkForm, extra=0, can_delete=True)
RelativeFormSet = inlineformset_factory(User, Relative, form=RelativeForm, extra=0, can_delete=True)


def _can_access(viewer, owner):
    return viewer.pk == owner.pk or viewer.is_admin_role


def _owner(request, uid):
    owner = request.user if uid is None else get_object_or_404(User, pk=uid)
    if not _can_access(request.user, owner):
        raise PermissionDenied
    return owner


@login_required
def objektivka_edit(request, uid=None):
    owner = _owner(request, uid)
    obj, _ = Objektivka.objects.get_or_create(user=owner)
    post = request.POST if request.method == "POST" else None
    form = ObjektivkaForm(post, instance=obj)
    work = WorkFormSet(post, instance=owner, prefix="w", queryset=owner.work_history.all())
    rel_qs = sorted(owner.relatives.all(), key=lambda r: r.sort_key)
    relatives = RelativeFormSet(post, instance=owner, prefix="r",
                                queryset=Relative.objects.filter(pk__in=[r.pk for r in rel_qs]))
    if post is not None:
        if form.is_valid() and work.is_valid() and relatives.is_valid():
            form.save()
            work.save()
            relatives.save()
            messages.success(request, "Ma'lumotnoma saqlandi.")
            here = reverse("objektivka") if uid is None else reverse("objektivka_of", args=[owner.pk])
            params = []
            if request.POST.get("tab") in ("main", "work", "rel"):
                params.append("tab=" + request.POST["tab"])
            if request.POST.get("after") in ("kirill", "lotin"):
                params.append("download=" + request.POST["after"])
            return redirect(here + ("?" + "&".join(params) if params else ""))
        messages.error(request, "Ba'zi maydonlarda xato bor — qizil bilan belgilangan joylarni tekshiring.")
    else:
        # sortlangan tartibda chiqsin
        relatives.forms.sort(key=lambda f: f.instance.sort_key)
    data, missing = collect(owner)
    err = {
        "main": bool(form.errors),
        "work": bool(work.non_form_errors()) or any(f.errors for f in work.forms) if post is not None else False,
        "rel": bool(relatives.non_form_errors()) or any(f.errors for f in relatives.forms) if post is not None else False,
    }
    tab = request.GET.get("tab") if request.GET.get("tab") in ("main", "work", "rel") else "main"
    for key in ("main", "work", "rel"):
        if err[key]:
            tab = key
            break
    total_checks = 10
    return render(request, "accounts/objektivka.html", {
        "form": form, "work": work, "relatives": relatives, "missing": missing, "owner": owner, "data": data,
        "err": err, "tab": tab, "progress": max(0, round(100 * (total_checks - len(missing)) / total_checks)),
        "is_self": owner.pk == request.user.pk, "download": request.GET.get("download") if request.GET.get("download") in ("kirill", "lotin") else "",
    })


@login_required
def objektivka_download(request, uid=None):
    owner = _owner(request, uid)
    cyr = request.GET.get("alifbo", "kirill") != "lotin"
    data, _ = collect(owner)
    buf = build_docx(data, cyrillic=cyr)
    return FileResponse(buf, as_attachment=True, filename=filename(data, cyrillic=cyr),
                        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
