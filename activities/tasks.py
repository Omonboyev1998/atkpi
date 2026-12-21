"""Topshiriqlar: mudir beradi, o'qituvchi bajaradi (ish yuklab yoki izoh bilan), mudir qabul qiladi."""
from datetime import date

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required, teacher_required
from accounts.forms import DATE, BootstrapMixin
from accounts.models import Role, User

from .context_processors import get_selected_year
from .forms import grouped_category_choices
from .models import Category, Notification, Task, TaskAssignment
from .notify import push
from .services import teachers_queryset

State = TaskAssignment.State


class TaskForm(BootstrapMixin, forms.ModelForm):
    assignees = forms.ModelMultipleChoiceField(label="Ijrochilar", queryset=User.objects.none(),
                                               widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Task
        fields = ["title", "description", "category", "deadline"]
        widgets = {"deadline": DATE, "description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        choices = grouped_category_choices()
        choices[0] = ("", "— Faoliyat turisiz (izoh bilan topshiriladi) —")
        self.fields["category"].choices = choices
        self.fields["assignees"].queryset = teachers_queryset().order_by("last_name", "first_name")
        self.fields["assignees"].label_from_instance = lambda u: u.full_name
        self._apply_bootstrap()

    def clean_deadline(self):
        d = self.cleaned_data["deadline"]
        if d < date.today():
            raise forms.ValidationError("Muddat o'tgan sana bo'lmasin.")
        return d


# --------------------------------------------------------------------------- mudir

@role_required(Role.MUDIR)
def task_list(request):
    year = get_selected_year(request)
    flt = request.GET.get("f", "active")
    tasks = Task.objects.filter(year=year).select_related("category", "created_by").annotate(
        total=Count("assignments"),
        done=Count("assignments", filter=Q(assignments__state=State.DONE)),
        submitted=Count("assignments", filter=Q(assignments__state=State.SUBMITTED)),
    )
    today = date.today()
    if flt == "active":
        tasks = tasks.filter(assignments__state__in=[State.NEW, State.PROGRESS, State.SUBMITTED]).distinct()
    elif flt == "overdue":
        tasks = tasks.filter(deadline__lt=today,
                             assignments__state__in=[State.NEW, State.PROGRESS, State.SUBMITTED]).distinct()
    elif flt == "done":
        tasks = tasks.exclude(assignments__state__in=[State.NEW, State.PROGRESS, State.SUBMITTED]).distinct()
    tasks = list(tasks)
    for t in tasks:
        t.percent = round(t.done * 100 / t.total) if t.total else 0
        t.overdue = t.deadline < today and t.done < t.total
    return render(request, "activities/task_list.html", {"tasks": tasks, "f": flt, "year": year})


@role_required(Role.MUDIR)
def task_create(request):
    year = get_selected_year(request)
    if not year:
        messages.error(request, "O'quv yili tanlanmagan.")
        return redirect("task_list")
    initial = {}
    if request.GET.get("ids"):
        initial["assignees"] = [int(x) for x in request.GET["ids"].split(",") if x.isdigit()]
    form = TaskForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            task = form.save(commit=False)
            task.year = year
            task.created_by = request.user
            task.save()
            users = list(form.cleaned_data["assignees"])
            TaskAssignment.objects.bulk_create([TaskAssignment(task=task, user=u) for u in users])
        url = reverse("my_tasks")
        push(users, f"Yangi topshiriq: «{task.title}». Muddat: {task.deadline:%d.%m.%Y}.", url,
             Notification.Kind.TASK, sender=request.user, absolute_url=request.build_absolute_uri(url))
        messages.success(request, f"Topshiriq {len(users)} ta o'qituvchiga yuborildi.")
        return redirect("task_detail", pk=task.pk)
    return render(request, "activities/task_form.html", {"form": form, "year": year})


@role_required(Role.MUDIR)
def task_detail(request, pk):
    task = get_object_or_404(Task.objects.select_related("category", "created_by"), pk=pk)
    items = task.assignments.select_related("user", "activity").order_by("state", "user__last_name")
    return render(request, "activities/task_detail.html", {"task": task, "items": items})


@role_required(Role.MUDIR)
@require_POST
def task_delete(request, pk):
    task = get_object_or_404(Task, pk=pk)
    task.delete()
    messages.success(request, "Topshiriq o'chirildi.")
    return redirect("task_list")


@role_required(Role.MUDIR)
@require_POST
def assignment_review(request, pk):
    """Izoh bilan topshirilgan natijani qabul qilish yoki qaytarish."""
    a = get_object_or_404(TaskAssignment.objects.select_related("task", "user"), pk=pk)
    accept = request.POST.get("decision") == "accept"
    a.feedback = request.POST.get("feedback", "").strip()[:1000]
    if accept:
        a.state, a.completed_at = State.DONE, timezone.now()
        text = f"Topshiriq qabul qilindi: «{a.task.title}»"
        kind = Notification.Kind.SUCCESS
    else:
        a.state = State.PROGRESS
        text = f"Topshiriq qaytarildi: «{a.task.title}». {a.feedback}".strip()
        kind = Notification.Kind.WARNING
    a.save(update_fields=["state", "completed_at", "feedback", "updated_at"])
    push([a.user], text, reverse("my_tasks"), kind, sender=request.user)
    messages.success(request, "Qabul qilindi." if accept else "Qaytarildi.")
    return redirect("task_detail", pk=a.task_id)


@role_required(Role.MUDIR)
def task_board(request):
    year = get_selected_year(request)
    items = TaskAssignment.objects.filter(task__year=year).select_related("task", "user", "activity")
    return render(request, "activities/task_board.html", {"columns": _columns(items), "mine": False})


def _columns(items):
    cols = {s: {"code": s, "label": label, "items": []} for s, label in State.choices}
    for a in items:
        cols[a.state]["items"].append(a)
    return list(cols.values())


# --------------------------------------------------------------------------- o'qituvchi

@teacher_required
def my_tasks(request):
    year = get_selected_year(request)
    items = request.user.task_assignments.filter(task__year=year).select_related("task", "task__category", "activity")
    return render(request, "activities/task_board.html", {"columns": _columns(items), "mine": True})


@teacher_required
@require_POST
def assignment_action(request, pk):
    a = get_object_or_404(TaskAssignment.objects.select_related("task"), pk=pk)
    if a.user_id != request.user.pk:
        raise PermissionDenied
    action = request.POST.get("action")
    if action == "start" and a.state == State.NEW:
        a.state = State.PROGRESS
        a.save(update_fields=["state", "updated_at"])
    elif action == "submit" and a.state in (State.NEW, State.PROGRESS) and not a.task.category_id:
        note = request.POST.get("note", "").strip()
        if not note:
            messages.error(request, "Bajarilgani haqida qisqa izoh yozing.")
            return redirect("my_tasks")
        a.state, a.note = State.SUBMITTED, note[:2000]
        a.save(update_fields=["state", "note", "updated_at"])
        mudir_users = [a.task.created_by] if a.task.created_by else []
        push(mudir_users, f"{request.user.short_name} topshiriqni bajardi: «{a.task.title}»",
             reverse("task_detail", args=[a.task_id]), Notification.Kind.TASK, sender=request.user, telegram_too=False)
        messages.success(request, "Topshiriq tekshiruvga yuborildi.")
    return redirect("my_tasks")


def link_activity(request, activity):
    """Ish yuklash formasi ?task=<id> bilan ochilgan bo'lsa — ishni topshiriqqa bog'laydi."""
    tid = request.GET.get("task") or request.POST.get("task")
    if not (tid and str(tid).isdigit()):
        return None
    a = TaskAssignment.objects.filter(pk=int(tid), user=request.user).select_related("task").first()
    if not a or a.state == State.DONE:
        return None
    a.activity, a.state = activity, State.SUBMITTED
    a.save(update_fields=["activity", "state", "updated_at"])
    return a


def sync_from_activity(activity):
    """Ish ko'rib chiqilganda unga bog'langan topshiriqlar holatini yangilaydi."""
    for a in activity.task_assignments.select_related("task"):
        if activity.status == "approved":
            a.state, a.completed_at = State.DONE, timezone.now()
        elif activity.status in ("revision", "rejected"):
            a.state = State.PROGRESS
        elif activity.status == "pending":
            a.state = State.SUBMITTED
        a.save(update_fields=["state", "completed_at", "updated_at"])
