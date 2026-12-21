"""Vakolatni taqsimlash: yo'nalish mas'ullari va mudir o'rinbosariga vaqtinchalik vakolat."""
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.forms import DATE, BootstrapMixin
from accounts.models import Role, User

from .models import Delegation, Group, Notification, ReviewerAssignment
from .notify import push

mudir_only = role_required(Role.MUDIR, allow_acting=False)


def _po_queryset():
    return User.objects.filter(is_active=True, role=Role.PO).order_by("last_name", "first_name")


class ReviewerForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ReviewerAssignment
        fields = ["user", "group"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = _po_queryset()
        self.fields["user"].label_from_instance = lambda u: u.full_name
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        if data.get("user") and data.get("group") and ReviewerAssignment.objects.filter(
                user=data["user"], group=data["group"]).exists():
            raise forms.ValidationError("Bu o'qituvchi shu yo'nalishga allaqachon mas'ul.")
        return data


class DelegationForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Delegation
        fields = ["deputy", "start_date", "end_date", "reason"]
        widgets = {"start_date": DATE, "end_date": DATE}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["deputy"].queryset = _po_queryset()
        self.fields["deputy"].label_from_instance = lambda u: u.full_name
        self._apply_bootstrap()

    def clean(self):
        data = super().clean()
        a, b = data.get("start_date"), data.get("end_date")
        if a and b:
            if b < a:
                self.add_error("end_date", "Tugash sanasi boshlanishidan oldin bo'lmasin.")
            elif b < timezone.localdate():
                self.add_error("end_date", "O'tib ketgan davrga vakolat berib bo'lmaydi.")
            elif Delegation.objects.filter(start_date__lte=b, end_date__gte=a).exists():
                raise forms.ValidationError("Bu davrda boshqa vakolat amalda. Avval uni tugating yoki sanalarni o'zgartiring.")
        return data


@mudir_only
def delegation_page(request):
    reviewer_form = ReviewerForm(prefix="r")
    delegation_form = DelegationForm(prefix="d", initial={"start_date": timezone.localdate()})
    if request.method == "POST":
        if "r-user" in request.POST:
            reviewer_form = ReviewerForm(request.POST, prefix="r")
            if reviewer_form.is_valid():
                ra = reviewer_form.save()
                url = reverse("review_queue")
                push([ra.user], f"Siz «{ra.get_group_display()}» yo'nalishi bo'yicha mas'ul etib belgilandingiz. "
                                "Shu yo'nalishdagi ishlarni ko'rib chiqishingiz mumkin.", url,
                     Notification.Kind.INFO, sender=request.user, absolute_url=request.build_absolute_uri(url))
                messages.success(request, f"{ra.user.short_name} — {ra.get_group_display().lower()} bo'yicha mas'ul.")
                return redirect("delegation")
        else:
            delegation_form = DelegationForm(request.POST, prefix="d")
            if delegation_form.is_valid():
                d = delegation_form.save(commit=False)
                d.created_by = request.user
                d.save()
                url = reverse("review_queue")
                push([d.deputy], f"Sizga {d.start_date:%d.%m.%Y}–{d.end_date:%d.%m.%Y} davrida kafedra mudiri vakolati "
                                 f"berildi{': ' + d.reason if d.reason else ''}.", url, Notification.Kind.INFO,
                     sender=request.user, absolute_url=request.build_absolute_uri(url))
                messages.success(request, f"{d.deputy.short_name}ga vakolat berildi.")
                return redirect("delegation")
    assignments = ReviewerAssignment.objects.select_related("user")
    by_group = [(code, label, [a for a in assignments if a.group == code]) for code, label in Group.choices]
    return render(request, "activities/delegation.html", {
        "reviewer_form": reviewer_form, "delegation_form": delegation_form, "by_group": by_group,
        "delegations": Delegation.objects.select_related("deputy", "created_by")[:20],
    })


@mudir_only
@require_POST
def reviewer_delete(request, pk):
    ra = get_object_or_404(ReviewerAssignment.objects.select_related("user"), pk=pk)
    ra.delete()
    messages.success(request, f"{ra.user.short_name} mas'uliyatdan ozod qilindi.")
    return redirect("delegation")


@mudir_only
@require_POST
def delegation_end(request, pk):
    """Amaldagi vakolatni muddatidan oldin tugatadi; hali boshlanmaganini o'chiradi."""
    d = get_object_or_404(Delegation, pk=pk)
    today = timezone.localdate()
    if d.start_date > today:
        d.delete()
        messages.success(request, "Rejalashtirilgan vakolat bekor qilindi.")
    elif d.end_date >= today:
        d.end_date = today - timedelta(days=1)
        if d.start_date == today:
            d.delete()
        else:
            d.save(update_fields=["end_date"])
        push([d.deputy], "Kafedra mudiri vakolati muddatidan oldin tugatildi.", "", Notification.Kind.INFO,
             sender=request.user)
        messages.success(request, "Vakolat tugatildi.")
    return redirect("delegation")
