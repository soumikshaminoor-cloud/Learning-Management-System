from django.urls import path

from . import views

app_name = "groups"

urlpatterns = [
    path("manage/groups/", views.group_list, name="list"),
    path("manage/groups/add/", views.group_create, name="add"),
    path("manage/groups/<int:pk>/", views.group_detail, name="detail"),
    path("manage/groups/<int:pk>/edit/", views.group_edit, name="edit"),
    path("manage/groups/<int:pk>/delete/", views.group_delete, name="delete"),
    path("manage/groups/<int:pk>/members/add/", views.group_add_members, name="add_members"),
    path("manage/groups/<int:pk>/members/<int:user_pk>/remove/", views.group_remove_member, name="remove_member"),
    path("manage/groups/<int:pk>/assignments/add/", views.assignment_create, name="assignment_add"),
    path("manage/assignments/<int:pk>/delete/", views.assignment_delete, name="assignment_delete"),
]
