from django.urls import path

from . import views

app_name = "engagement"

urlpatterns = [
    path("notifications/", views.notification_list, name="notifications"),
    path("notifications/read-all/", views.notification_read_all, name="notifications_read_all"),
    path("notifications/<int:pk>/open/", views.notification_open, name="notification_open"),
    path("leaderboard/", views.leaderboard, name="leaderboard"),
    path("achievements/", views.achievements, name="achievements"),
    path("glossary/", views.glossary, name="glossary"),
    path("manage/glossary/", views.glossary_manage, name="glossary_manage"),
    path("manage/glossary/<int:pk>/edit/", views.glossary_edit, name="glossary_edit"),
    path("manage/glossary/<int:pk>/delete/", views.glossary_delete, name="glossary_delete"),
]
