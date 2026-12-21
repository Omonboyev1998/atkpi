"""Baholash: KPI reyting, davriy hisobotlar (dekanatga), mudirning o'qituvchiga izohlari."""
from datetime import date, timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.forms import DATE, BootstrapMixin
from accounts.models import Role, User

from . import pdf
from .context_processors import get_selected_year
from .models import Notification, PeriodicReport, TeacherNote
from .notify import push
from .services import rating, semester_bounds


# --------------------------------------------------------------------------- reyting

@login_required
def rating_view(request):
    """Reyting kafedradagi barcha o'qituvchilarga ochiq: kim qancha ish qilgani ko'rinib turadi."""
    if not (request.user.is_teacher or request.user.can_review_any):
        raise PermissionDenied
    year = get_selected_year(request)
    rows, prev = rating(year) if year else ([], None)
    me = next((r for r in rows if r["user"].pk == request.user.pk), None)
    return render(request, "activities/rating.html", {"rows": rows, "prev": prev, "year": year, "me": me,
                                                      "total": len(rows)})


# --------------------------------------------------------------------------- davriy hisobot

class PeriodicReportForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = PeriodicReport
        fields = ["title", "start_date", "end_date", "conclusion"]
        widgets = {"start_date": DATE, "end_date": DATE, "conclusion": forms.Textarea(attrs={"rows": 6})}

    def __init__(self, *args, year=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.year = year
        self.fields["conclusion"].help_text = ("Bajarilgan asosiy ishlar, kamchiliklar va ularni bartaraf etish bo'yicha "
                                               "takliflar. Hisobot oxirida mudir imzosi oldidan chiqadi.")
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        a, b = data.get("start_date"), data.get("end_date")
        if a and b and b < a:
            self.add_error("end_date", "Davr oxiri boshidan oldin bo'lmasin.")
        return data


def _presets(year):
    today = date.today()
    first_this = today.replace(day=1)
    last_prev = first_this - timedelta(days=1)
    (s1a, s1b), (s2a, s2b) = semester_bounds(year)
    return [
        ("O'tgan oy", last_prev.replace(day=1), last_prev),
        ("Joriy oy", first_this, today),
        ("1-semestr", s1a, s1b),
        ("2-semestr", s2a, s2b),
        ("O'quv yili", year.start_date, year.end_date),
    ]


@role_required(Role.MUDIR)
def periodic_reports(request):
    year = get_selected_year(request)
    if not year:
        messages.error(request, "O'quv yili tanlanmagan.")
        return redirect("dashboard")
    (s1a, s1b), _ = semester_bounds(year)
    initial = {"title": f"{year.name} o'quv yili 1-semestr hisoboti", "start_date": s1a, "end_date": s1b}
    form = PeriodicReportForm(request.POST or None, initial=initial, year=year)
    if request.method == "POST" and form.is_valid():
        rep = form.save(commit=False)
        rep.year, rep.created_by = year, request.user
        rep.save()
        messages.success(request, "Hisobot saqlandi. PDF yangi oynada ochiladi.")
        return redirect(reverse("periodic_report_list") + f"?open={rep.pk}")
    return render(request, "activities/periodic_reports.html", {
        "form": form, "items": PeriodicReport.objects.filter(year=year).select_related("created_by"),
        "presets": _presets(year), "open": int(request.GET["open"]) if request.GET.get("open", "").isdigit() else "",
    })


@role_required(Role.MUDIR)
def periodic_report_pdf(request, pk):
    rep = get_object_or_404(PeriodicReport.objects.select_related("year"), pk=pk)
    return pdf.periodic_pdf(rep)


@role_required(Role.MUDIR)
@require_POST
def periodic_report_delete(request, pk):
    get_object_or_404(PeriodicReport, pk=pk).delete()
    messages.success(request, "Hisobot o'chirildi.")
    return redirect("periodic_report_list")


# --------------------------------------------------------------------------- mudir izohlari

class TeacherNoteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = TeacherNote
        fields = ["kind", "text", "visible_to_teacher"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


def notes_for(viewer, teacher):
    qs = TeacherNote.objects.filter(teacher=teacher).select_related("author")
    if viewer.can_review and viewer.pk != teacher.pk:
        return qs
    if viewer.pk == teacher.pk:
        return qs.filter(visible_to_teacher=True)
    return qs.none()


@role_required(Role.MUDIR)
@require_POST
def note_add(request, pk):
    teacher = get_object_or_404(User, pk=pk, role__in=[Role.MUDIR, Role.PO])
    if teacher.pk == request.user.pk:
        raise PermissionDenied
    form = TeacherNoteForm(request.POST)
    if form.is_valid():
        note = form.save(commit=False)
        note.teacher, note.author = teacher, request.user
        note.save()
        if note.visible_to_teacher:
            kind = {"warning": Notification.Kind.WARNING, "praise": Notification.Kind.SUCCESS}.get(
                note.kind, Notification.Kind.INFO)
            url = reverse("teacher_detail", args=[teacher.pk]) + "#izohlar"
            push([teacher], f"Kafedra mudiridan {note.get_kind_display().lower()}: {note.text}", url, kind,
                 sender=request.user, absolute_url=request.build_absolute_uri(url))
        messages.success(request, "Izoh saqlandi" + (" va o'qituvchiga yuborildi." if note.visible_to_teacher else "."))
    else:
        messages.error(request, "Izoh matnini yozing.")
    return redirect(reverse("teacher_detail", args=[pk]) + "#izohlar")


@role_required(Role.MUDIR)
@require_POST
def note_delete(request, pk):
    note = get_object_or_404(TeacherNote, pk=pk)
    if note.author_id != request.user.pk and not request.user.is_admin_role:
        raise PermissionDenied
    tid = note.teacher_id
    note.delete()
    messages.success(request, "Izoh o'chirildi.")
    return redirect(reverse("teacher_detail", args=[tid]) + "#izohlar")
