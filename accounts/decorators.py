from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles, allow_acting=True):
    """Faqat ko'rsatilgan rollarga ruxsat beradi. Administrator hamma joyga kiradi.
    Mudir sahifalariga vakolat berilgan o'rinbosar ham kiradi (allow_acting=False bo'lsa — yo'q)."""
    from .models import Role

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            user = request.user
            if user.is_admin_role or user.role in roles or (
                    allow_acting and Role.MUDIR in roles and user.is_acting_mudir):
                return view(request, *args, **kwargs)
            raise PermissionDenied
        return wrapper

    return decorator


def teacher_required(view):
    """Mudir yoki PO (o'z ishlarini yuklaydiganlar)."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.is_teacher:
            return view(request, *args, **kwargs)
        raise PermissionDenied
    return wrapper


def reviewer_required(view):
    """Mudir huquqli foydalanuvchi yoki yo'nalish mas'uli (tasdiqlash navbati uchun)."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.can_review_any:
            return view(request, *args, **kwargs)
        raise PermissionDenied
    return wrapper
