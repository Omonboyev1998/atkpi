import mimetypes
from pathlib import Path
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.decorators import reviewer_required, role_required, teacher_required
from accounts import telegram
from accounts.documents import document_sections
from accounts.models import LanguageCertificate, Position, Role, User

from . import control, exports, extract, notify, pdf, tasks
from .context_processors import get_selected_year
from .forms import ActivityForm, PlanImportForm, ReviewForm
from .models import Activity, ActivityLog, Category, Group, IndividualNorm, PlanNorm, Status, TaskAssignment
from .review import apply_review
from .services import activities_for, group_comparison, kafedra_progress, monthly_dynamics, resolve_plan, teachers_queryset, user_progress
from .shir_import import import_shir, parse_norm

INLINE_TYPES = {"pdf", "jpg", "jpeg", "png"}


# ---------------------------------------------------------------- bosh sahifa
@login_required
def dashboard(request):
    user = request.user
    year = get_selected_year(request)
    ctx = {"year": year}
    if user.is_teacher:
        ctx["progress"] = user_progress(user, year)
        ctx["recent"] = activities_for(user).select_related("category", "year", "user")[:6]
        if not user.can_review:
            _, all_results = kafedra_progress(year)
            ctx["chart_monthly"] = monthly_dynamics(year, user)
            ctx["chart_groups"] = group_comparison(all_results, user)
        ctx["my_tasks"] = list(user.task_assignments.filter(task__year=year).exclude(state="done")
                               .select_related("task")[:5]) if year else []
        ctx["revision_items"] = list(Activity.objects.filter(user=user, status=Status.REVISION)
                                     .select_related("category")[:10])
        if year:
            from .control import debts
            from .shir import posts_of
            from .services import post_plans
            ctx["debts"] = debts(user, year)
            ctx["shir_posts"] = posts_of(user)
            if user.has_extra_post:
                ctx["post_summary"] = post_plans(user, year)
            from .services import rating
            rows, _ = rating(year)
            me = next((r for r in rows if r["user"].pk == user.pk), None)
            if me:
                ctx["my_rank"] = {"me": me, "total": len(rows), "leader": rows[0] if rows and rows[0]["score"] else None}
        soon = timezone.localdate() + timedelta(days=LanguageCertificate.EXPIRING_DAYS)
        ctx["expiring_certs"] = list(user.language_certificates.filter(expiry_date__lte=soon))
    if user.can_review:
        _, results = kafedra_progress(year)
        ctx["chart_monthly"] = monthly_dynamics(year)
        ctx["chart_groups"] = group_comparison(results)
        ctx["expected"] = control.annotate_status(results, year)
        ctx["overdue_tasks"] = TaskAssignment.objects.filter(
            task__year=year, task__deadline__lt=timezone.localdate()).exclude(state="done").count() if year else 0
        ctx["laggards"] = sorted([r for r in results if r["status"] in ("risk", "behind")], key=lambda r: r["diff"])
        results.sort(key=lambda r: (r["overall"] is None, -(r["overall"] or 0)))
        ctx["kafedra"] = results
        ctx["kafedra_overall"] = (
            round(sum(r["overall"] for r in results if r["overall"] is not None)
                  / max(1, len([r for r in results if r["overall"] is not None])))
            if results else None
        )
        pending = Activity.objects.filter(status=Status.PENDING).select_related("user", "category")
        if not user.is_admin_role:
            pending = pending.exclude(user=user)
        ctx["pending"] = pending[:8]
    if user.is_admin_role:
        ctx["stats"] = {
            "users": User.objects.filter(is_active=True).count(),
            "teachers": teachers_queryset().count(),
            "activities": Activity.objects.filter(year=year).count() if year else 0,
            "approved": Activity.objects.filter(year=year, status=Status.APPROVED).count() if year else 0,
            "norms": PlanNorm.objects.filter(year=year).count() if year else 0,
        }
    return render(request, "activities/dashboard.html", ctx)


# ---------------------------------------------------------------- o'z ishlari
@teacher_required
def activity_list(request):
    year = get_selected_year(request)
    qs = activities_for(request.user).select_related("category", "year", "user")
    if year and request.GET.get("all") != "1":
        qs = qs.filter(year=year)
    status = request.GET.get("status", "")
    group = request.GET.get("group", "")
    cat = request.GET.get("category", "")
    if status:
        qs = qs.filter(status=status)
    if group:
        qs = qs.filter(category__group=group)
    if cat.isdigit():
        qs = qs.filter(category_id=int(cat))
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "activities/activity_list.html", {
        "page": page, "status": status, "group": group, "cat": cat,
        "statuses": Status.choices, "groups": Group.choices,
        "categories": Category.objects.filter(is_active=True),
    })


@teacher_required
def activity_create(request):
    year = get_selected_year(request)
    if not year:
        messages.error(request, "O'quv yili hali kiritilmagan. Administratorga murojaat qiling.")
        return redirect("dashboard")
    initial = {"date": timezone.localdate(), "quantity": 1}
    if request.GET.get("category", "").isdigit():
        initial["category"] = int(request.GET["category"])
    # ORCID'dan o'tkazilgan ish: maydonlarni oldindan to'ldirish
    code = request.GET.get("category_code", "")
    if code:
        cat = Category.objects.filter(code=code, is_active=True).first()
        if cat:
            initial["category"] = cat.pk
    task_a = None
    if request.GET.get("task", "").isdigit():
        task_a = TaskAssignment.objects.filter(pk=int(request.GET["task"]), user=request.user) \
            .select_related("task").first()
        if task_a:
            initial.setdefault("title", task_a.task.title)
            if task_a.task.category_id:
                initial["category"] = task_a.task.category_id
    for key, limit in (("title", 500), ("source", 300)):
        if request.GET.get(key):
            initial[key] = request.GET[key][:limit]
    link = request.GET.get("link", "")
    if link.startswith(("https://", "http://")):
        initial["link"] = link[:200]
    d = request.GET.get("date", "")
    if d:
        try:
            initial["date"] = date.fromisoformat(d)
        except ValueError:
            pass
    form = ActivityForm(request.POST or None, request.FILES or None, initial=initial, user=request.user)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.user = request.user
        obj.year = year
        if obj.file and hasattr(request.FILES.get("file"), "name"):
            obj.original_filename = request.FILES["file"].name[:255]
        obj.save()
        form.save_m2m()
        obj.co_users.remove(obj.user)
        ActivityLog.record(obj, request.user, ActivityLog.Action.CREATED)
        notify.notify_new_activity(obj)
        tasks.link_activity(request, obj)
        telegram.notify_new_activity(obj, request.build_absolute_uri(reverse("activity_detail", args=[obj.pk])))
        messages.success(request, "Ish yuklandi va kafedra mudiri tasdig'iga yuborildi.")
        return redirect("activity_detail", pk=obj.pk)
    return render(request, "activities/activity_form.html", {
        "form": form, "year": year, "hints": _category_hints(), "title": "Yangi ish yuklash",
        "ai_enabled": extract.ai_enabled(), "task_a": task_a,
    })


@teacher_required
def activity_edit(request, pk):
    obj = get_object_or_404(Activity, pk=pk)
    if not obj.can_edit(request.user):
        raise PermissionDenied
    form = ActivityForm(request.POST or None, request.FILES or None, instance=obj, user=request.user)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if "file" in request.FILES:
            obj.original_filename = request.FILES["file"].name[:255]
        # Qayta tahrirlangan ish yana tasdiqlashga yuboriladi.
        obj.status = Status.PENDING
        obj.reviewed_by = None
        obj.reviewed_at = None
        obj.save()
        form.save_m2m()
        obj.co_users.remove(obj.user)
        ActivityLog.record(obj, request.user, ActivityLog.Action.UPDATED)
        tasks.sync_from_activity(obj)
        notify.notify_new_activity(obj, resubmitted=True)
        telegram.notify_new_activity(obj, request.build_absolute_uri(reverse("activity_detail", args=[obj.pk])),
                                     resubmitted=True)
        messages.success(request, "O'zgarishlar saqlandi va qayta tasdiqlashga yuborildi.")
        return redirect("activity_detail", pk=obj.pk)
    return render(request, "activities/activity_form.html", {
        "form": form, "year": obj.year, "hints": _category_hints(), "title": "Ishni tahrirlash", "obj": obj,
        "ai_enabled": extract.ai_enabled(),
    })


@teacher_required
def activity_delete(request, pk):
    obj = get_object_or_404(Activity, pk=pk)
    if not obj.can_delete(request.user):
        raise PermissionDenied
    if request.method == "POST":
        ActivityLog.record(obj, request.user, ActivityLog.Action.DELETED)
        if obj.file:
            obj.file.delete(save=False)
        obj.delete()
        messages.success(request, "Ish o'chirildi.")
        return redirect("activity_list")
    return render(request, "activities/activity_confirm_delete.html", {"obj": obj})


@login_required
def activity_detail(request, pk):
    obj = get_object_or_404(Activity.objects.select_related("user", "category", "year", "reviewed_by"), pk=pk)
    if not obj.can_view(request.user):
        raise PermissionDenied
    form = None
    if obj.can_review(request.user) and obj.status in (Status.PENDING, Status.APPROVED, Status.REVISION):
        form = ReviewForm(request.POST or None, activity=obj)
        if request.method == "POST" and form.is_valid():
            d = form.cleaned_data
            msg = apply_review(request, obj, d["decision"], d["comment"], quantity=d.get("quantity"),
                               checked=d.get("checks"))
            messages.success(request, msg)
            nxt = _next_pending(request.user, exclude=obj.pk)
            return redirect("activity_detail", pk=nxt.pk) if nxt and request.POST.get("next") else redirect("review_queue")
    logs = obj.logs.select_related("actor")[:30] if obj.can_view(request.user) else []
    return render(request, "activities/activity_detail.html", {
        "obj": obj, "form": form, "inline": obj.file_ext in INLINE_TYPES, "logs": logs,
        "can_delete": obj.can_delete(request.user),
    })


@login_required
def activity_file(request, pk):
    obj = get_object_or_404(Activity, pk=pk)
    if not obj.can_view(request.user):
        raise PermissionDenied
    if not obj.file:
        raise Http404
    try:
        fh = obj.file.open("rb")
    except FileNotFoundError:
        raise Http404("Fayl topilmadi")
    name = obj.original_filename or obj.file.name.rsplit("/", 1)[-1]
    ctype = mimetypes.guess_type(obj.file.name)[0] or "application/octet-stream"
    as_attachment = obj.file_ext not in INLINE_TYPES or request.GET.get("download") == "1"
    return FileResponse(fh, as_attachment=as_attachment, filename=name, content_type=ctype)


@teacher_required
@require_POST
def activity_extract(request):
    """Yuklangan hujjatdan forma maydonlarini to'ldirish uchun ma'lumot (JSON)."""
    f = request.FILES.get("file")
    if not f:
        return JsonResponse({"ok": False, "message": "Fayl tanlanmagan."}, status=400)
    ext = Path(f.name).suffix.lower()
    if ext not in {".pdf", ".jpg", ".jpeg", ".png"}:
        return JsonResponse({"ok": False, "message": "Faqat PDF, JPG yoki PNG fayldan ma'lumot olish mumkin."})
    if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        return JsonResponse({"ok": False, "message": f"Fayl {settings.MAX_UPLOAD_MB} MB dan katta."})
    result = extract.extract(f.read(), f.name, f.content_type or "")
    return JsonResponse({"ok": bool(result["fields"]), **result})


def _category_hints():
    return {c.pk: {"hint": c.hint, "unit": c.unit, "required": c.file_required}
            for c in Category.objects.filter(is_active=True)}


def _pending_for(user):
    from .review import pending_for
    return pending_for(user)


def _next_pending(user, exclude=None):
    qs = _pending_for(user)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.first()


# ---------------------------------------------------------------- mudir
@reviewer_required
def review_queue(request):
    qs = _pending_for(request.user)
    teacher = request.GET.get("teacher", "")
    group = request.GET.get("group", "")
    if teacher.isdigit():
        qs = qs.filter(user_id=int(teacher))
    if group:
        qs = qs.filter(category__group=group)
    recent = (Activity.objects.exclude(status=Status.PENDING).filter(reviewed_by=request.user)
              .select_related("user", "category").order_by("-reviewed_at")[:10])
    return render(request, "activities/review_queue.html", {
        "items": qs, "recent": recent, "teacher": teacher, "group": group,
        "teachers": teachers_queryset(), "groups": [g for g in Group.choices if request.user.review_groups is None
                                                    or g[0] in request.user.review_groups],
    })


@reviewer_required
@require_POST
def review_bulk(request):
    """Tanlangan ishlarni birdaniga tasdiqlash (tekshiruv ro'yxati 'ommaviy' deb qayd etiladi)."""
    ids = [int(x) for x in request.POST.getlist("ids") if x.isdigit()]
    done = skipped = 0
    for obj in Activity.objects.filter(pk__in=ids, status=Status.PENDING).select_related("category", "user"):
        if not obj.can_review(request.user):
            skipped += 1
            continue
        apply_review(request, obj, "approve", "Ommaviy tasdiqlash", checked=obj.checklist_items(), bulk=True)
        done += 1
    if done:
        messages.success(request, f"{done} ta ish tasdiqlandi.")
    if skipped or not done:
        messages.warning(request, f"{skipped} ta ish o'tkazib yuborildi (siz ishtirokchisiz yoki holati o'zgargan)."
                         if skipped else "Hech qanday ish tanlanmadi.")
    return redirect("review_queue")


@role_required(Role.MUDIR)
def audit_log(request):
    logs = ActivityLog.objects.select_related("actor", "owner", "activity")
    actor = request.GET.get("actor", "")
    action = request.GET.get("action", "")
    if actor.isdigit():
        logs = logs.filter(actor_id=int(actor))
    if action:
        logs = logs.filter(action=action)
    page = Paginator(logs, 40).get_page(request.GET.get("page"))
    return render(request, "activities/audit_log.html", {
        "page": page, "actor": actor, "action": action, "actions": ActivityLog.Action.choices,
        "actors": User.objects.filter(activity_actions__isnull=False).distinct(),
    })


@role_required(Role.MUDIR)
def staff_export(request):
    from .exports import staff_xlsx
    users = teachers_queryset().order_by("last_name", "first_name").prefetch_related(
        "education_records", "qualification_courses", "language_certificates")
    return staff_xlsx(users)


@role_required(Role.MUDIR)
def teacher_list(request):
    year = get_selected_year(request)
    users = teachers_queryset()
    q = request.GET.get("q", "").strip()
    pos = request.GET.get("position", "")
    if q:
        users = users.filter(Q(last_name__icontains=q) | Q(first_name__icontains=q))
    if pos:
        users = users.filter(position=pos)
    _, results = kafedra_progress(year, users)
    expected = control.annotate_status(results, year)
    return render(request, "activities/teacher_list.html", {
        "expected": expected,
        "results": results, "q": q, "position": pos, "positions": Position.choices, "year": year,
    })


@login_required
def teacher_detail(request, pk):
    teacher = get_object_or_404(User, pk=pk)
    if not (request.user.pk == teacher.pk or request.user.can_review):
        raise PermissionDenied
    year = get_selected_year(request)
    acts = activities_for(teacher).select_related("category", "year", "user")
    if year:
        acts = acts.filter(year=year)
    counts = acts.aggregate(
        total=Count("id", distinct=True),
        approved=Count("id", filter=Q(status=Status.APPROVED), distinct=True),
        pending=Count("id", filter=Q(status=Status.PENDING), distinct=True),
        rejected=Count("id", filter=Q(status=Status.REJECTED), distinct=True),
    )
    ctx = {
        "teacher": teacher, "year": year, "progress": user_progress(teacher, year),
        "activities": acts[:50], "counts": counts, "is_self": request.user.pk == teacher.pk,
    }
    ctx.update(document_sections(request.user, teacher))
    from .shir import posts_of
    ctx["shir_posts"] = posts_of(teacher)
    if year and teacher.has_extra_post:
        from .services import post_plans
        ctx["post_summary"] = post_plans(teacher, year)
    if year:
        from .services import rating
        _rows, _ = rating(year)
        ctx["rank"] = next((r for r in _rows if r["user"].pk == teacher.pk), None)
        ctx["rank_total"] = len(_rows)
    from .evaluation import TeacherNoteForm, notes_for
    ctx["notes"] = notes_for(request.user, teacher)
    ctx["note_form"] = TeacherNoteForm() if request.user.can_review and request.user.pk != teacher.pk else None
    return render(request, "activities/teacher_detail.html", ctx)


@role_required(Role.MUDIR)
def plan_individual(request, pk):
    """Mudir alohida o'qituvchi rejasini moslaydi. O'z rejasini faqat administrator o'zgartiradi."""
    teacher = get_object_or_404(User, pk=pk, role__in=[Role.MUDIR, Role.PO])
    if teacher.pk == request.user.pk and not request.user.is_admin_role:
        raise PermissionDenied
    year = get_selected_year(request)
    if not year:
        messages.error(request, "O'quv yili tanlanmagan.")
        return redirect("teacher_detail", pk=pk)
    cats = list(Category.objects.filter(is_active=True))
    from .services import plan_parts_for, resolve_plan_parts
    by_pos = defaultdict(dict)
    for n in PlanNorm.objects.filter(year=year, position__in=[p for p, _, _ in teacher.position_parts()]):
        by_pos[n.position][n.category_id] = n
    parts = plan_parts_for(teacher, by_pos)
    existing = {o.category_id: o for o in IndividualNorm.objects.filter(year=year, user=teacher)}
    errors = {}
    if request.method == "POST":
        changed = 0
        for c in cats:
            raw = request.POST.get(f"v_{c.pk}", "").strip().replace(",", ".")
            comment = request.POST.get(f"c_{c.pk}", "").strip()[:255]
            cur = existing.get(c.pk)
            if raw == "":
                if cur:
                    cur.delete()
                    changed += 1
                continue
            try:
                value = Decimal(raw)
                if value < 0 or value > 1000:
                    raise InvalidOperation
            except InvalidOperation:
                errors[c.pk] = raw
                continue
            if cur and cur.value == value and cur.comment == comment:
                continue
            IndividualNorm.objects.update_or_create(
                year=year, user=teacher, category=c,
                defaults={"value": value, "comment": comment, "set_by": request.user})
            changed += 1
        if not errors:
            messages.success(request, f"{teacher.short_name} rejasi saqlandi ({changed} ta o'zgarish).")
            return redirect("teacher_detail", pk=pk)
        messages.error(request, "Ba'zi kataklarda son noto'g'ri kiritilgan — ular saqlanmadi.")
        existing = {o.category_id: o for o in IndividualNorm.objects.filter(year=year, user=teacher)}
    rows = []
    for c in cats:
        cat_parts = [(nd.get(c.pk), r, label) for nd, r, label in parts]
        norm = cat_parts[0][0] if cat_parts else None
        base_plan, base_display, base_title, _ = resolve_plan_parts(cat_parts, None)
        rows.append({"category": c, "norm": norm, "base_display": base_display, "base_title": base_title,
                     "individual": existing.get(c.pk), "error": errors.get(c.pk)})
    return render(request, "activities/plan_individual.html", {
        "teacher": teacher, "year": year, "rows": rows, "groups": Group.choices,
    })


@role_required(Role.MUDIR)
def report(request):
    year = get_selected_year(request)
    cats, results = kafedra_progress(year)
    group = request.GET.get("group", "")
    shown = [c for c in cats if not group or c.group == group]
    shown_ids = {c.id for c in shown}
    for r in results:
        r["shown"] = [row for row in r["rows"] if row.category.id in shown_ids]
    return render(request, "activities/report.html", {
        "year": year, "cats": shown, "results": results, "group": group, "groups": Group.choices,
    })


@role_required(Role.MUDIR)
def report_export(request):
    year = get_selected_year(request)
    cats, results = kafedra_progress(year)
    return exports.kafedra_xlsx(year, cats, results)


@role_required(Role.MUDIR)
def report_pdf(request):
    year = get_selected_year(request)
    cats, results = kafedra_progress(year)
    return pdf.kafedra_pdf(year, cats, results)


@login_required
def teacher_pdf(request, pk):
    teacher = get_object_or_404(User, pk=pk)
    if not (request.user.pk == teacher.pk or request.user.can_review):
        raise PermissionDenied
    year = get_selected_year(request)
    acts = list(activities_for(teacher, year).select_related("category").order_by("date")) if year else []
    return pdf.teacher_pdf(teacher, year, user_progress(teacher, year), acts)


@login_required
def teacher_export(request, pk):
    teacher = get_object_or_404(User, pk=pk)
    if not (request.user.pk == teacher.pk or request.user.can_review):
        raise PermissionDenied
    year = get_selected_year(request)
    acts = activities_for(teacher, year).select_related("category", "user") if year else []
    return exports.teacher_xlsx(teacher, year, user_progress(teacher, year), acts)


# ---------------------------------------------------------------- reja
@login_required
def plan(request):
    year = get_selected_year(request)
    cats = list(Category.objects.filter(is_active=True))
    norms = {}
    if year:
        for n in PlanNorm.objects.filter(year=year):
            norms[(n.category_id, n.position)] = n
    rows = []
    for code, label in Group.choices:
        items = [c for c in cats if c.group == code]
        if items:
            rows.append((label, [(c, [norms.get((c.id, p)) for p, _ in Position.choices]) for c in items]))
    return render(request, "activities/plan.html", {
        "year": year, "rows": rows, "positions": Position.choices,
    })


@role_required()
def plan_edit(request):
    year = get_selected_year(request)
    if not year:
        messages.error(request, "Avval o'quv yilini yarating (Boshqaruv paneli → O'quv yillari).")
        return redirect("plan")
    cats = list(Category.objects.filter(is_active=True))
    existing = {(n.category_id, n.position): n for n in PlanNorm.objects.filter(year=year)}
    if request.method == "POST":
        changed = 0
        for c in cats:
            for p, _ in Position.choices:
                raw = request.POST.get(f"n_{c.id}_{p}", "").strip()
                cur = existing.get((c.id, p))
                if not raw:
                    if cur:
                        cur.delete()
                        changed += 1
                    continue
                value, text = parse_norm(raw)
                if cur and cur.text == text and cur.value == value:
                    continue
                PlanNorm.objects.update_or_create(year=year, category=c, position=p,
                                                  defaults={"value": value, "text": text})
                changed += 1
        year.notes = request.POST.get("notes", year.notes)
        year.save(update_fields=["notes"])
        messages.success(request, f"Reja saqlandi ({changed} ta katak o'zgardi).")
        return redirect("plan")
    grid = [(c, [(p, existing.get((c.id, p))) for p, _ in Position.choices]) for c in cats]
    return render(request, "activities/plan_edit.html", {"year": year, "grid": grid, "positions": Position.choices})


@role_required()
def plan_import(request):
    form = PlanImportForm(request.POST or None, request.FILES or None,
                          initial={"year": get_selected_year(request)})
    if request.method == "POST" and form.is_valid():
        try:
            stats = import_shir(form.cleaned_data["file"], form.cleaned_data["year"])
        except ValueError as e:
            form.add_error("file", str(e))
        except Exception:
            form.add_error("file", "Faylni o'qib bo'lmadi. U SHIR namunasidagi .xlsx fayl ekanini tekshiring.")
        else:
            messages.success(request, f"Reja import qilindi: {stats['positions']} ta lavozim, "
                                      f"{stats['norms']} ta norma.")
            return redirect("plan")
    return render(request, "activities/plan_import.html", {"form": form})
