"""O'qituvchining o'zi ro'yxatdan o'tishi va administrator tasdig'i."""
from django.conf import settings
from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .decorators import role_required
from .forms import ApproveForm, RegistrationForm
from .models import Approval, Role, User


def _notify(users, text, url, kind="info", request=None):
    from activities.models import Notification
    from activities.notify import push

    kinds = {"info": Notification.Kind.INFO, "success": Notification.Kind.SUCCESS,
             "warning": Notification.Kind.WARNING}
    push(list(users), text, url, kinds[kind],
         absolute_url=request.build_absolute_uri(url) if request and url else "")


def register(request):
    if not settings.ALLOW_REGISTRATION:
        raise Http404
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        _notify(User.objects.filter(role=Role.ADMIN, is_active=True),
                f"Yangi ro'yxatdan o'tish arizasi: {user.full_name}. Lavozim va stajni belgilab tasdiqlang.",
                reverse("user_list") + "?holat=pending", "warning", request)
        request.session["registered_name"] = user.first_name
        return redirect("register_done")
    return render(request, "registration/register.html", {"form": form})


def register_done(request):
    return render(request, "registration/register_done.html",
                  {"name": request.session.pop("registered_name", "")})


@role_required()
@require_POST
def approve(request, pk):
    user = get_object_or_404(User, pk=pk, approval__in=[Approval.PENDING, Approval.REJECTED])
    form = ApproveForm(request.POST, instance=user, prefix=f"a{pk}")
    if not form.is_valid():
        errors = "; ".join(f"{form.fields[k].label}: {' '.join(v)}" for k, v in form.errors.items())
        messages.error(request, f"{user.full_name} tasdiqlanmadi — {errors}")
        return redirect(reverse("user_list") + "?holat=pending")
    user = form.save(commit=False)
    user.approval = Approval.APPROVED
    user.rejection_reason = ""
    user.is_active = True
    user.save()
    _notify([user], f"Ro'yxatdan o'tishingiz tasdiqlandi. Lavozim: {user.get_position_display()}, "
                    f"staj: {user.pedagogical_experience} yil. Profilingizni to'ldiring.",
            reverse("profile_edit"), "success", request)
    messages.success(request, f"{user.full_name} tasdiqlandi va tizimga kira oladi.")
    return redirect(reverse("user_list") + ("?holat=pending" if User.objects.filter(
        approval=Approval.PENDING).exists() else ""))


@role_required()
@require_POST
def reject(request, pk):
    user = get_object_or_404(User, pk=pk, approval=Approval.PENDING)
    user.approval = Approval.REJECTED
    user.rejection_reason = request.POST.get("reason", "").strip()[:300]
    user.is_active = False
    user.save(update_fields=["approval", "rejection_reason", "is_active"])
    messages.success(request, f"{user.full_name} arizasi rad etildi.")
    return redirect(reverse("user_list") + "?holat=pending")
