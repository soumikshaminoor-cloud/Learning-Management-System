from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

handler403 = "common.views.permission_denied"
handler404 = "common.views.not_found"
handler500 = "common.views.server_error"

urlpatterns = [
    path("", include("dashboard.urls")),
    path("", include("accounts.urls")),
    path("", include("courses.urls")),
    path("", include("enrollments.urls")),
    path("", include("assessments.urls")),
    path("", include("certificates.urls")),
    path("", include("engagement.urls")),
    path("", include("groups.urls")),
]

if settings.DEBUG:
    # Only public thumbnails live under MEDIA_ROOT. In production serve them with the web server.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
