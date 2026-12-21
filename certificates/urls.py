from django.urls import path

from . import admin_views as adm, views

app_name = "certificates"

urlpatterns = [
    path("certificates/", views.my_certificates, name="mine"),
    path("certificates/<str:certificate_id>/download/", views.download, name="download"),
    path("certificates/generate/<int:course_pk>/", views.generate, name="generate"),
    path("verify/", views.verify, name="verify_form"),
    path("verify/<str:certificate_id>/", views.verify, name="verify"),
    # administrator
    path("manage/certificates/", adm.certificate_list, name="manage_list"),
    path("manage/certificates/issue/<int:attempt_pk>/", adm.certificate_issue, name="manage_issue"),
    path("manage/certificates/<int:pk>/regenerate/", adm.certificate_regenerate, name="manage_regenerate"),
]
