from django.conf import settings


def site(request):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        layout = "layouts/admin.html" if user.is_lms_admin else "layouts/student.html"
    else:
        layout = "layouts/public.html"
    return {
        "PLATFORM_NAME": settings.PLATFORM_NAME,
        "PLATFORM_SHORT_NAME": settings.PLATFORM_SHORT_NAME,
        "base_layout": layout,
    }
