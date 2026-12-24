"""Mudir nazorati: kutilgan bajarilish, orqada qolayotganlar, nazorat nuqtalari, eslatmalar, hujjatlar nazorati."""
from datetime import date, timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.forms import DATE, BootstrapMixin
from accounts.models import IdentityDocument, Role, User

from .context_processors import get_selected_year
from .models import Checkpoint, Notification
from .notify import push
from .services import kafedra_progress, teachers_queryset

RISK_MARGIN = 15  # kutilgandan shuncha foizgacha past — "xavf ostida", undan ko'p — "orqada"


# --------------------------------------------------------------------------- hisoblash

def expected_percent(year, on=None):
    """Nazorat nuqtalari bo'yicha (bo'lmasa — yil bo'yi tekis) bugungi kutilgan bajarilish foizi."""
    if not year:
        return None
    on = on or date.today()
    points = [(year.start_date, 0)]
    points += [(c.date, c.target_percent) for c in year.checkpoints.order_by("date")]
    if points[-1][1] < 100 and points[-1][0] < year.end_date:
        points.append((year.end_date, 100))
    if on <= points[0][0]:
        return 0
    for (d0, p0), (d1, p1) in zip(points, points[1:]):
        if on <= d1:
            span = (d1 - d0).days or 1
            return round(p0 + (p1 - p0) * (on - d0).days / span)
    return points[-1][1]


def lag_status(overall, expected):
    """('ok'|'risk'|'behind'|None, farq)"""
    if overall is None or expected is None:
        return None, None
    diff = overall - expected
    if diff >= 0:
        return "ok", diff
    if diff >= -RISK_MARGIN:
        return "risk", diff
    return "behind", diff


def annotate_status(results, year):
    exp = expected_percent(year)
    for r in results:
        r["expected"] = exp
        r["status"], r["diff"] = lag_status(r["overall"], exp)
    return exp


def laggards(year):
    _, results = kafedra_progress(year)
    exp = annotate_status(results, year)
    out = [r for r in results if r["status"] in ("risk", "behind")]
    out.sort(key=lambda r: r["diff"])
    return exp, out


# --------------------------------------------------------------------------- nazorat nuqtalari

class CheckpointForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Checkpoint
        fields = ["title", "date", "target_percent"]
        widgets = {"date": DATE}

    def __init__(self, *args, year=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.year = year
        self.fields["target_percent"].widget.attrs.update({"min": 1, "max": 100})
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        d, p = data.get("date"), data.get("target_percent")
        if self.year and d and not (self.year.start_date <= d <= self.year.end_date):
            self.add_error("date", f"Sana {self.year.name} o'quv yili ichida bo'lishi kerak.")
        if p is not None and not (1 <= p <= 100):
            self.add_error("target_percent", "1 dan 100 gacha bo'lsin.")
        if self.year and d and Checkpoint.objects.filter(year=self.year, date=d).exclude(pk=self.instance.pk).exists():
            self.add_error("date", "Bu sanada nazorat nuqtasi allaqachon bor.")
        return data


@role_required(Role.MUDIR)
def checkpoints(request):
    year = get_selected_year(request)
    if not year:
        messages.error(request, "O'quv yili tanlanmagan.")
        return redirect("dashboard")
    form = CheckpointForm(request.POST or None, year=year)
    if request.method == "POST" and form.is_valid():
        cp = form.save(commit=False)
        cp.year = year
        cp.save()
        messages.success(request, "Nazorat nuqtasi qo'shildi.")
        return redirect("checkpoints")
    items = list(year.checkpoints.all())
    return render(request, "activities/checkpoints.html", {
        "year": year, "items": items, "form": form, "expected": expected_percent(year),
        "show_end": not items or items[-1].target_percent < 100,
    })


@role_required(Role.MUDIR)
@require_POST
def checkpoint_delete(request, pk):
    get_object_or_404(Checkpoint, pk=pk).delete()
    messages.success(request, "Nazorat nuqtasi o'chirildi.")
    return redirect("checkpoints")


# --------------------------------------------------------------------------- eslatmalar

def default_reminder(r):
    u = r["user"]
    name = " ".join(x for x in [u.first_name, u.middle_name] if x) or u.short_name
    if r.get("overall") is not None and r.get("expected") is not None:
        return (f"Hurmatli {name}! Shaxsiy ish rejangiz bajarilishi hozir {r['overall']}% (bugungi kutilgan "
                f"ko'rsatkich {r['expected']}%). Iltimos, bajargan ishlaringizni tizimga yuklang.")
    return f"Hurmatli {name}! Iltimos, bajargan ishlaringizni tizimga o'z vaqtida yuklab boring."


@role_required(Role.MUDIR)
def reminder(request):
    """Bir yoki bir nechta o'qituvchiga eslatma (tizimda va Telegram'da)."""
    year = get_selected_year(request)
    ids = [int(x) for x in (request.POST.getlist("ids") or request.GET.get("ids", "").split(",")) if str(x).isdigit()]
    if request.GET.get("laggards") == "1":
        _, rows = laggards(year)
        ids = [r["user"].pk for r in rows]
    users = list(teachers_queryset().filter(pk__in=ids))
    _, results = kafedra_progress(year, users)
    annotate_status(results, year)
    if request.method == "POST":
        text = request.POST.get("text", "").strip()
        personal = request.POST.get("personal") == "1"
        if not users:
            messages.error(request, "Qabul qiluvchi tanlanmagan.")
        else:
            url = reverse("dashboard")
            for r in results:
                body = default_reminder(r) if personal or not text else text
                push([r["user"]], body, url, Notification.Kind.WARNING, sender=request.user,
                     absolute_url=request.build_absolute_uri(url))
            messages.success(request, f"{len(users)} ta o'qituvchiga eslatma yuborildi.")
            back = request.POST.get("back", "")
            if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
                return redirect(back)
            return redirect("teacher_list")
    return render(request, "activities/reminder.html", {
        "results": results, "ids": ",".join(str(u.pk) for u in users),
        "sample": default_reminder(results[0]) if results else "", "back": request.GET.get("back", ""),
    })


# --------------------------------------------------------------------------- hujjatlar nazorati

def years_ago(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:  # 29-fevral
        return d.replace(year=d.year - years, day=28)


@role_required(Role.MUDIR)
def documents_control(request):
    today = date.today()
    period = settings.QUALIFICATION_PERIOD_YEARS
    soon = today + timedelta(days=90)
    users = list(teachers_queryset().prefetch_related(
        "education_records", "title_records", "qualification_courses", "language_certificates"))
    with_id = set(IdentityDocument.objects.filter(user__in=users).values_list("user_id", flat=True))
    rows = []
    for u in users:
        edu, titles = list(u.education_records.all()), list(u.title_records.all())
        courses, langs = list(u.qualification_courses.all()), list(u.language_certificates.all())
        no_file = sum(1 for x in edu + titles + courses + langs if not x.file)
        last_course = max((c.end_date for c in courses), default=None)
        course_due = last_course is None or last_course < years_ago(today, period)
        expired = [c for c in langs if c.expiry_date and c.expiry_date < today]
        expiring = [c for c in langs if c.expiry_date and today <= c.expiry_date <= soon]
        problems = (not edu) + (u.pk not in with_id) + (no_file > 0) + course_due + bool(expired)
        rows.append({"user": u, "edu": len(edu), "has_id": u.pk in with_id, "no_file": no_file,
                     "last_course": last_course, "course_due": course_due, "langs": len(langs),
                     "expired": expired, "expiring": expiring, "problems": problems})
    rows.sort(key=lambda r: (-r["problems"], r["user"].last_name))
    return render(request, "activities/documents_control.html", {"rows": rows, "period": period})


# --------------------------------------------------------------------------- o'qituvchining qolgan ishlari

def _human_left(days):
    if days < 0:
        return "o'quv yili tugagan"
    months, rest = divmod(days, 30)
    if months and rest:
        return f"{months} oy {rest} kun"
    return f"{months} oy" if months else f"{rest} kun"


def debts(user, year, on=None):
    """O'qituvchi rejasidan qolgan ishlar: nima, qancha, qancha vaqt qoldi va qaysilari kechikmoqda.

    «Kechikmoqda» — bugungi kutilgan bajarilish (nazorat nuqtalari bo'yicha) miqdoridan kam bajarilgan."""
    from decimal import Decimal

    from .services import fmt_num, user_progress

    if not year or not user.is_teacher:
        return None
    on = on or date.today()
    expected = expected_percent(year, on) or 0
    progress = user_progress(user, year)
    items = []
    for r in progress["rows"]:
        if not r.plan or r.done >= r.plan:
            continue
        from decimal import ROUND_HALF_UP
        # bugungacha kutilgan miqdor, butun songa yaxlitlangan (0,76 → 1; 0,4 → 0 — hali kechikmagan)
        need_now = min(r.plan, (r.plan * Decimal(expected) / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        items.append({
            "category": r.category, "plan": r.plan, "done": r.done, "pending": r.pending,
            "left": r.plan - r.done, "left_text": fmt_num(r.plan - r.done),
            "late": need_now > 0 and r.done < need_now, "need_now": fmt_num(need_now),
        })
    items.sort(key=lambda x: (not x["late"], -x["left"], x["category"].order))
    days_left = (year.end_date - on).days
    next_cp = year.checkpoints.filter(date__gte=on).order_by("date").first()
    return {
        "items": items, "late_count": sum(1 for i in items if i["late"]), "count": len(items),
        "days_left": days_left, "left_text": _human_left(days_left), "end_date": year.end_date,
        "expected": expected, "overall": progress["overall"] or 0, "next_checkpoint": next_cp,
        "status": lag_status(progress["overall"] or 0, expected)[0],
    }
