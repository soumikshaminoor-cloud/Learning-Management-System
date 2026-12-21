from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("go/", views.role_redirect, name="redirect"),
    path("dashboard/", views.student_dashboard, name="student"),
    path("manage/", views.admin_dashboard, name="admin"),
    path("manage/reports/", views.reports, name="reports"),
    path("manage/reports/export.csv", views.reports_export, name="reports_export"),
]
