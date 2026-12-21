
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import LoginForm, ProfileForm, RegistrationForm


class RoleAwareLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        nxt = self.get_redirect_url()

        if nxt and url_has_allowed_host_and_scheme(
            nxt,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        ):
            return nxt

        return str(reverse_lazy("dashboard:redirect"))


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:redirect")

    form = RegistrationForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        user = form.save()

        login(
            request,
            user,
            backend="accounts.backends.EmailOrUsernameBackend",
        )

        messages.success(
            request,
            f"Welcome, {user.first_name}! Your account has been created.",
        )

        return redirect("dashboard:redirect")

    return render(
        request,
        "accounts/register.html",
        {"form": form},
    )


@login_required
def profile(request):
    form = ProfileForm(
        request.POST or None,
        request.FILES or None,
        instance=request.user,
    )

    if request.user.is_lms_admin:
        form.fields.pop("leaderboard_visible", None)

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            "Your profile has been updated successfully.",
        )

        return redirect("accounts:profile")

    return render(
        request,
        "accounts/profile.html",
        {"form": form},
    )


class ChangePasswordView(PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(
            self.request,
            "Your password has been changed.",
        )

        return super().form_valid(form)
