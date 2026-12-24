from django.conf import settings

from .models import AcademicYear, Activity, Status


def get_selected_year(request):
    """?year= parametri yoki sessiyadagi tanlov; bo'lmasa joriy o'quv yili."""
    yid = request.GET.get("year")
    if yid and yid.isdigit():
        year = AcademicYear.objects.filter(pk=int(yid)).first()
        if year:
            request.session["year_id"] = year.pk
            return year
    sid = request.session.get("year_id")
    if sid:
        year = AcademicYear.objects.filter(pk=sid).first()
        if year:
            return year
    return AcademicYear.current()


def site(request):
    ctx = {
        "SITE_TITLE": settings.SITE_TITLE,
        "KAFEDRA_NAME": settings.KAFEDRA_NAME,
        "ORG_NAME": settings.ORG_NAME,
        "ALLOW_REGISTRATION": settings.ALLOW_REGISTRATION,
    }
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        ctx["years"] = AcademicYear.objects.all()
        unread = user.notifications.filter(read_at__isnull=True)
        ctx["unread_count"] = unread.count()
        ctx["latest_notifications"] = list(user.notifications.all()[:6])
        if user.is_teacher:
            ctx["active_task_count"] = user.task_assignments.filter(state__in=["new", "progress"]).count()
        ctx["selected_year"] = get_selected_year(request)
        if user.is_teacher and request.session.pop("debt_reminder", False):
            from .control import debts
            d = debts(user, ctx["selected_year"])
            if d and d["count"]:
                ctx["debt_popup"] = d
        if user.can_review_any:
            from .review import pending_for
            ctx["pending_review_count"] = pending_for(user).count()
        if user.is_admin_role:
            from accounts.models import Approval, User
            ctx["pending_signup_count"] = User.objects.filter(approval=Approval.PENDING).count()
    return ctx
