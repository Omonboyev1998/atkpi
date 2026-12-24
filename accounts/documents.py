"""Shaxsiy hujjatlar: ID karta, ma'lumoti va ilmiy darajalari, ilmiy unvonlar, malaka oshirish, til sertifikatlari.

Kim nimani ko'radi:
  * egasi va administrator — hammasini ko'radi va o'zgartiradi;
  * kafedra mudiri — ID kartadan tashqari hammasini ko'radi (o'zgartira olmaydi);
  * ID karta / pasport nusxasini faqat egasi va administrator ko'radi.
"""
import mimetypes
from pathlib import Path

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import UploadedFile
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import DATE, BootstrapMixin
from .models import (
    AcademicTitleRecord, EducationRecord, IdentityDocument, LanguageCertificate, QualificationCourse, User,
    sync_degree_and_title,
)

DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
INLINE_EXT = {"pdf", "jpg", "jpeg", "png"}


# --------------------------------------------------------------------------- formalar

class PersonalDocFormMixin(BootstrapMixin):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        f = self.fields["file"]
        f.widget = forms.ClearableFileInput()
        f.widget.attrs["accept"] = ",".join(sorted(DOC_EXTENSIONS))
        f.help_text = f"PDF yoki JPG/PNG rasm, {settings.MAX_UPLOAD_MB} MB gacha."
        self._apply_bootstrap()

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if isinstance(f, UploadedFile):
            if Path(f.name).suffix.lower() not in DOC_EXTENSIONS:
                raise forms.ValidationError("Faqat PDF, JPG yoki PNG fayl yuklash mumkin.")
            if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
                raise forms.ValidationError(f"Fayl hajmi {settings.MAX_UPLOAD_MB} MB dan oshmasligi kerak.")
        return f

    def _check_dates(self, start, end, end_field, message):
        data = self.cleaned_data
        if data.get(start) and data.get(end) and data[end] < data[start]:
            self.add_error(end_field, message)


class IdentityForm(PersonalDocFormMixin, forms.ModelForm):
    class Meta:
        model = IdentityDocument
        fields = ["doc_type", "issue_date", "expiry_date", "file"]
        widgets = {"issue_date": DATE, "expiry_date": DATE}

    def clean(self):
        data = super().clean()
        self._check_dates("issue_date", "expiry_date", "expiry_date", "Amal qilish muddati berilgan sanadan keyin bo'lishi kerak.")
        if not data.get("file"):
            self.add_error("file", "Hujjat nusxasini yuklang.")
        return data


class EducationForm(PersonalDocFormMixin, forms.ModelForm):
    class Meta:
        model = EducationRecord
        fields = ["level", "institution", "specialty", "date", "doc_number", "file"]
        widgets = {"date": DATE}
        help_texts = {"level": "Bakalavr va magistr — ikki alohida yozuv; 5 yillik oliy ma'lumot — «Mutaxassis»."}


class TitleForm(PersonalDocFormMixin, forms.ModelForm):
    class Meta:
        model = AcademicTitleRecord
        fields = ["title", "issued_by", "date", "doc_number", "file"]
        widgets = {"date": DATE}


class CourseForm(PersonalDocFormMixin, forms.ModelForm):
    class Meta:
        model = QualificationCourse
        fields = ["name", "organization", "start_date", "end_date", "hours", "certificate_number", "file"]
        widgets = {"start_date": DATE, "end_date": DATE}

    def clean(self):
        data = super().clean()
        self._check_dates("start_date", "end_date", "end_date", "Tugash sanasi boshlanish sanasidan oldin bo'lmasin.")
        return data


class LanguageForm(PersonalDocFormMixin, forms.ModelForm):
    class Meta:
        model = LanguageCertificate
        fields = ["language", "certificate", "level", "issue_date", "expiry_date", "file"]
        widgets = {"issue_date": DATE, "expiry_date": DATE,
                   "certificate": forms.TextInput(attrs={"list": "cert-types"})}

    def clean(self):
        data = super().clean()
        self._check_dates("issue_date", "expiry_date", "expiry_date", "Amal qilish muddati olingan sanadan keyin bo'lishi kerak.")
        return data


# --------------------------------------------------------------------------- bo'limlar

def _d(v):
    return v.strftime("%d.%m.%Y") if v else "—"


DOC_KINDS = {
    "talim": {
        "model": EducationRecord, "form": EducationForm, "related": "education_records",
        "title": "Ma'lumoti va ilmiy darajalari", "add": "Diplom qo'shish", "icon": "icon-[tabler--school]",
        "hint": "Har bir diplom alohida yoziladi: bakalavr va magistraturani tamomlaganlar ikkalasini ham kiritadi. "
                "5 yillik oliy ma'lumot (2000-yillargacha) — bitta «Mutaxassis (5 yillik)» yozuvi. PhD va DSc ham "
                "alohida. Hisobotlarda har biri o'z bandida chiqadi.",
        "columns": [
            ("Daraja", lambda o: o.get_level_display()),
            ("Qayerda", lambda o: o.institution),
            ("Mutaxassislik", lambda o: o.specialty or "—"),
            ("Qachon", lambda o: _d(o.date)),
            ("Diplom raqami", lambda o: o.doc_number or "—"),
        ],
    },
    "unvon": {
        "model": AcademicTitleRecord, "form": TitleForm, "related": "title_records",
        "title": "Ilmiy unvonlari", "add": "Unvon qo'shish", "icon": "icon-[tabler--award]",
        "columns": [
            ("Unvon", lambda o: o.get_title_display()),
            ("Kim bergan", lambda o: o.issued_by),
            ("Qachon", lambda o: _d(o.date)),
            ("Attestat raqami", lambda o: o.doc_number or "—"),
        ],
    },
    "malaka": {
        "model": QualificationCourse, "form": CourseForm, "related": "qualification_courses",
        "title": "Malaka oshirish", "add": "Sertifikat qo'shish", "icon": "icon-[tabler--certificate]",
        "columns": [
            ("Kurs", lambda o: o.name),
            ("Qayerda", lambda o: o.organization),
            ("Muddati", lambda o: f"{_d(o.start_date)} – {_d(o.end_date)}"),
            ("Soat", lambda o: o.hours or "—"),
            ("Sertifikat raqami", lambda o: o.certificate_number or "—"),
        ],
    },
    "til": {
        "model": LanguageCertificate, "form": LanguageForm, "related": "language_certificates",
        "title": "Til sertifikatlari", "add": "Sertifikat qo'shish", "icon": "icon-[tabler--language]",
        "columns": [
            ("Til", lambda o: o.get_language_display()),
            ("Sertifikat", lambda o: o.certificate),
            ("Daraja", lambda o: o.level),
            ("Olingan", lambda o: _d(o.issue_date)),
            ("Qachongacha", lambda o: _d(o.expiry_date) if o.expiry_date else "muddatsiz"),
        ],
    },
}


def can_manage(viewer, owner):
    return viewer.pk == owner.pk or viewer.is_admin_role


def can_view(viewer, owner):
    return can_manage(viewer, owner) or viewer.can_review


def can_view_identity(viewer, owner):
    return viewer.pk == owner.pk or viewer.is_admin_role


def document_sections(viewer, owner):
    """Shablon uchun: bo'limlar ro'yxati va ID karta (ruxsat bo'lsa)."""
    sections = []
    for kind, meta in DOC_KINDS.items():
        rows = []
        for obj in getattr(owner, meta["related"]).all():
            rows.append({"obj": obj, "cells": [fn(obj) for _, fn in meta["columns"]]})
        sections.append({"kind": kind, "meta": meta, "headers": [h for h, _ in meta["columns"]], "rows": rows})
    identity = None
    show_identity = can_view_identity(viewer, owner)
    if show_identity:
        identity = IdentityDocument.objects.filter(user=owner).first()
    return {
        "doc_owner": owner,
        "doc_sections": sections,
        "show_identity": show_identity,
        "identity": identity,
        "can_manage_docs": can_manage(viewer, owner),
    }


def _back(owner):
    return reverse("documents_of", args=[owner.pk])


# --------------------------------------------------------------------------- view'lar

@login_required
def documents(request, uid=None):
    owner = request.user if uid is None else get_object_or_404(User, pk=uid)
    if not can_view(request.user, owner):
        raise PermissionDenied
    ctx = document_sections(request.user, owner)
    ctx["is_self"] = owner.pk == request.user.pk
    return render(request, "accounts/documents.html", ctx)


def _store_original_name(request, obj):
    up = request.FILES.get("file")
    if up is not None:
        obj.original_filename = up.name[:255]


@login_required
def doc_edit(request, uid, kind, pk=None):
    owner = get_object_or_404(User, pk=uid)
    if not can_manage(request.user, owner):
        raise PermissionDenied
    meta = DOC_KINDS.get(kind)
    if not meta:
        raise Http404
    model = meta["model"]
    instance = get_object_or_404(model, pk=pk, user=owner) if pk else model(user=owner)
    old_file = instance.file.name if pk and instance.file else None
    initial = {}
    if kind == "talim" and not pk and request.GET.get("eski") == "1":
        # Eski profildagi «Tamomlagan OTM» ma'lumotini diplom yozuviga o'tkazish (darajani foydalanuvchi tanlaydi)
        initial = {"institution": owner.education_institution, "specialty": owner.specialty}
        if owner.graduation_year:
            from datetime import date as _date
            initial["date"] = _date(owner.graduation_year, 6, 30)
    form = meta["form"](request.POST or None, request.FILES or None, instance=instance, initial=initial or None)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.user = owner
        _store_original_name(request, obj)
        if not obj.file:
            obj.original_filename = ""
        obj.save()
        if old_file and old_file != obj.file.name:
            obj.file.storage.delete(old_file)
        if kind in ("talim", "unvon"):
            sync_degree_and_title(owner)
        messages.success(request, "Hujjat saqlandi.")
        return redirect(_back(owner))
    return render(request, "accounts/doc_form.html", {
        "form": form, "meta": meta, "owner": owner, "obj": instance if pk else None, "kind": kind,
        "back": _back(owner),
    })


@login_required
@require_POST
def doc_delete(request, uid, kind, pk):
    owner = get_object_or_404(User, pk=uid)
    if not can_manage(request.user, owner):
        raise PermissionDenied
    meta = DOC_KINDS.get(kind)
    if not meta:
        raise Http404
    obj = get_object_or_404(meta["model"], pk=pk, user=owner)
    if obj.file:
        obj.file.delete(save=False)
    obj.delete()
    messages.success(request, "Hujjat o'chirildi.")
    return redirect(_back(owner))


@login_required
def identity_edit(request, uid):
    owner = get_object_or_404(User, pk=uid)
    if not can_manage(request.user, owner):
        raise PermissionDenied
    instance = IdentityDocument.objects.filter(user=owner).first() or IdentityDocument(user=owner)
    old_file = instance.file.name if instance.pk and instance.file else None
    form = IdentityForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.user = owner
        _store_original_name(request, obj)
        obj.save()
        if old_file and old_file != obj.file.name:
            obj.file.storage.delete(old_file)
        messages.success(request, "Shaxsni tasdiqlovchi hujjat saqlandi.")
        return redirect(_back(owner))
    meta = {"title": "Shaxsni tasdiqlovchi hujjat", "icon": "icon-[tabler--id]"}
    return render(request, "accounts/doc_form.html", {
        "form": form, "meta": meta, "owner": owner, "obj": instance if instance.pk else None, "kind": "shaxs",
        "back": _back(owner), "identity_note": True,
    })


@login_required
@require_POST
def identity_delete(request, uid):
    owner = get_object_or_404(User, pk=uid)
    if not can_manage(request.user, owner):
        raise PermissionDenied
    obj = get_object_or_404(IdentityDocument, user=owner)
    if obj.file:
        obj.file.delete(save=False)
    obj.delete()
    messages.success(request, "Shaxsni tasdiqlovchi hujjat o'chirildi.")
    return redirect(_back(owner))


@login_required
def doc_file(request, kind, pk):
    if kind == "shaxs":
        obj = get_object_or_404(IdentityDocument, pk=pk)
        allowed = can_view_identity(request.user, obj.user)
    else:
        meta = DOC_KINDS.get(kind)
        if not meta:
            raise Http404
        obj = get_object_or_404(meta["model"], pk=pk)
        allowed = can_view(request.user, obj.user)
    if not allowed:
        raise PermissionDenied
    if not obj.file:
        raise Http404
    try:
        fh = obj.file.open("rb")
    except FileNotFoundError:
        raise Http404("Fayl topilmadi")
    name = obj.original_filename or obj.file.name.rsplit("/", 1)[-1]
    ctype = mimetypes.guess_type(obj.file.name)[0] or "application/octet-stream"
    as_attachment = obj.file_ext not in INLINE_EXT or request.GET.get("download") == "1"
    resp = FileResponse(fh, as_attachment=as_attachment, filename=name, content_type=ctype)
    resp["Cache-Control"] = "private, no-store"
    return resp
