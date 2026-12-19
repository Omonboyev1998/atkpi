from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Faqat ko'rsatilgan rollarga ruxsat beradi. Administrator hamma joyga kiradi."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            user = request.user
            if user.is_admin_role or user.role in roles:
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
