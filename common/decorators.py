from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def admin_required(view):
    """Only LMS administrators. Anonymous users go to login; students get a 403."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_lms_admin:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def student_required(view):
    """Only students. Administrators are sent to their own dashboard."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if request.user.is_lms_admin:
            messages.info(request, "That page is for students. Showing the administrator dashboard instead.")
            return redirect("dashboard:admin")
        return view(request, *args, **kwargs)

    return wrapper
