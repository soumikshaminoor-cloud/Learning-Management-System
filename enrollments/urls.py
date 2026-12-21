from django.urls import path

from . import admin_views as adm, views

app_name = "enrollments"

urlpatterns = [
    path("courses/<slug:slug>/enroll/", views.enroll, name="enroll"),
    path("my-courses/", views.my_courses, name="my_courses"),
    path("learn/<slug:slug>/", views.learn, name="learn"),
    path("learn/<slug:slug>/lessons/<int:pk>/", views.lesson_detail, name="lesson"),
    path("learn/<slug:slug>/lessons/<int:pk>/complete/", views.lesson_complete, name="lesson_complete"),
    path("history/", views.learning_history, name="history"),
    # administrator
    path("manage/enrollments/", adm.enrollment_list, name="manage_list"),
    path("manage/enrollments/assign/", adm.enrollment_assign, name="manage_assign"),
    path("manage/enrollments/<int:pk>/remove/", adm.enrollment_remove, name="manage_remove"),
]
