from django.urls import path

from . import admin_views as adm, views

app_name = "courses"

urlpatterns = [
    path("courses/", views.course_list, name="list"),
    path("courses/<slug:slug>/", views.course_detail, name="detail"),
    path("files/lesson/<int:pk>/", views.lesson_resource, name="lesson_resource"),
    path("files/video/<int:pk>/", views.lesson_video, name="lesson_video"),
    path("files/material/<int:pk>/", views.material_download, name="material_download"),
    # administrator
    path("manage/courses/", adm.course_list, name="manage_list"),
    path("manage/courses/add/", adm.course_create, name="manage_add"),
    path("manage/courses/<int:pk>/", adm.course_manage, name="manage_detail"),
    path("manage/courses/<int:pk>/edit/", adm.course_edit, name="manage_edit"),
    path("manage/courses/<int:pk>/publish/", adm.course_toggle_publish, name="manage_publish"),
    path("manage/courses/<int:pk>/archive/", adm.course_archive, name="manage_archive"),
    path("manage/courses/<int:pk>/delete/", adm.course_delete, name="manage_delete"),
    path("manage/courses/<int:course_pk>/lessons/add/", adm.lesson_create, name="lesson_add"),
    path("manage/lessons/<int:pk>/edit/", adm.lesson_edit, name="lesson_edit"),
    path("manage/lessons/<int:pk>/delete/", adm.lesson_delete, name="lesson_delete"),
    path("manage/lessons/<int:pk>/move/<str:direction>/", adm.lesson_move, name="lesson_move"),
    path("manage/courses/<int:course_pk>/materials/add/", adm.material_create, name="material_add"),
    path("manage/materials/<int:pk>/delete/", adm.material_delete, name="material_delete"),
]
