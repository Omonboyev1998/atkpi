from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from . import importer
from .decorators import role_required
from .forms import AdminSetPasswordForm, ProfileForm, UserAdminForm
from .models import Role, User


@login_required
def profile(request):
    return redirect("teacher_detail", pk=request.user.pk) if request.user.is_teacher else redirect("profile_edit")


PROFILE_SECTIONS = [
    ("Asosiy ma'lumotlar", ["last_name", "first_name", "middle_name", "gender", "birth_date", "phone", "email", "photo"]),
    ("Ma'lumoti", ["education_institution", "graduation_year", "specialty"]),
    ("Ilmiy daraja va unvon", ["academic_degree", "academic_title", "science_field"]),
    ("Ilmiy profillar", ["orcid", "scopus_id", "google_scholar", "h_index", "scopus_citations", "bio"]),
]


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profil ma'lumotlari saqlandi.")
        return redirect("profile")
    return render(request, "accounts/profile_form.html", {
        "form": form, "sections": PROFILE_SECTIONS,
        "telegram_enabled": bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_BOT_USERNAME),
        "telegram_bot": settings.TELEGRAM_BOT_USERNAME,
        "scopus_enabled": bool(settings.SCOPUS_API_KEY),
    })


@login_required
def user_photo(request, pk):
    """Rasmlar ochiq URL bilan berilmaydi — faqat tizimga kirganlar ko'radi."""
    obj = get_object_or_404(User, pk=pk)
    if not obj.photo:
        raise Http404
    try:
        return FileResponse(obj.photo.open("rb"))
    except FileNotFoundError:
        raise Http404


@role_required()
def user_list(request):
    from .forms import ApproveForm
    from .models import Approval

    status = request.GET.get("holat", "")
    users = User.objects.all()
    pending = list(User.objects.filter(approval=Approval.PENDING).order_by("date_joined"))
    for p in pending:
        p.approve_form = ApproveForm(instance=p, prefix=f"a{p.pk}", initial={"rate": 1})
    if status in (Approval.PENDING, Approval.REJECTED):
        users = users.filter(approval=status)
    else:
        users = users.exclude(approval=Approval.PENDING)
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    if q:
        users = users.filter(Q(last_name__icontains=q) | Q(first_name__icontains=q) | Q(username__icontains=q))
    if role:
        users = users.filter(role=role)
    return render(request, "accounts/user_list.html", {
        "users": users, "q": q, "role": role, "roles": Role.choices, "pending": pending, "status": status,
        "rejected_count": User.objects.filter(approval=Approval.REJECTED).count()})


@role_required()
def user_create(request):
    form = UserAdminForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"{user.full_name} qo'shildi.")
        return redirect("user_list")
    return render(request, "accounts/user_form.html", {"form": form, "title": "Yangi foydalanuvchi"})


@role_required()
def user_edit(request, pk):
    obj = get_object_or_404(User, pk=pk)
    form = UserAdminForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        if obj == request.user and (form.cleaned_data["role"] != Role.ADMIN or not form.cleaned_data["is_active"]):
            form.add_error(None, "O'zingizning administrator rolingizni olib tashlay yoki hisobingizni o'chira olmaysiz.")
        else:
            form.save()
            messages.success(request, "Foydalanuvchi ma'lumotlari saqlandi.")
            return redirect("user_list")
    return render(request, "accounts/user_form.html", {"form": form, "title": obj.full_name, "obj": obj})


@role_required()
def user_set_password(request, pk):
    obj = get_object_or_404(User, pk=pk)
    form = AdminSetPasswordForm(obj, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{obj.full_name} uchun yangi parol o'rnatildi.")
        return redirect("user_list")
    return render(request, "accounts/password_set.html", {"form": form, "obj": obj})


@role_required()
def user_import(request):
    results = None
    if request.method == "POST":
        f = request.FILES.get("file")
        if not f or not f.name.lower().endswith(".xlsx"):
            messages.error(request, "Excel (.xlsx) faylni tanlang.")
        elif f.size > 5 * 1024 * 1024:
            messages.error(request, "Fayl hajmi 5 MB dan oshmasin.")
        else:
            try:
                results = importer.import_users(f)
            except ValueError as e:
                messages.error(request, str(e))
            else:
                ok = sum(1 for r in results if r["ok"])
                bad = len(results) - ok
                if ok:
                    messages.success(request, f"{ok} ta foydalanuvchi qo'shildi.")
                if bad:
                    messages.warning(request, f"{bad} ta qator xato sababli qo'shilmadi — quyidagi jadvalga qarang.")
    resp = render(request, "accounts/user_import.html", {
        "results": results, "has_passwords": bool(results and any(r["password"] for r in results)),
    })
    resp["Cache-Control"] = "no-store"  # sahifada parollar bo'lishi mumkin
    return resp


@role_required()
def user_import_template(request):
    resp = HttpResponse(importer.build_template(),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="oqituvchilar_shablon.xlsx"'
    return resp
