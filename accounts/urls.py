from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import admin_views, views

app_name = "accounts"

urlpatterns = [
    path("accounts/login/", views.RoleAwareLoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("accounts/register/", views.register, name="register"),
    path("accounts/profile/", views.profile, name="profile"),
    path("accounts/password/change/", views.ChangePasswordView.as_view(), name="password_change"),
    # Password reset flow
    path("accounts/password-reset/", auth_views.PasswordResetView.as_view(
        template_name="registration/password_reset_form.html",
        email_template_name="registration/password_reset_email.txt",
        subject_template_name="registration/password_reset_subject.txt",
        success_url=reverse_lazy("accounts:password_reset_done")), name="password_reset"),
    path("accounts/password-reset/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="registration/password_reset_done.html"), name="password_reset_done"),
    path("accounts/reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="registration/password_reset_confirm.html",
        success_url=reverse_lazy("accounts:password_reset_complete")), name="password_reset_confirm"),
    path("accounts/reset/done/", auth_views.PasswordResetCompleteView.as_view(
        template_name="registration/password_reset_complete.html"), name="password_reset_complete"),
    # Administrator: user management
    path("manage/users/", admin_views.user_list, name="user_list"),
    path("manage/users/<int:pk>/", admin_views.user_detail, name="user_detail"),
    path("manage/users/<int:pk>/edit/", admin_views.user_edit, name="user_edit"),
    path("manage/users/<int:pk>/toggle-active/", admin_views.user_toggle_active, name="user_toggle_active"),
]
