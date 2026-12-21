
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from common.forms import BootstrapFormMixin

User = get_user_model()


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    username = forms.CharField(
        label="Username or email",
        widget=forms.TextInput(attrs={"autofocus": True}),
    )


class RegistrationForm(BootstrapFormMixin, UserCreationForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("first_name", "last_name", "email"):
            self.fields[f].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists."
            )
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.is_staff = False
        user.is_superuser = False

        if commit:
            user.save()

        return user


class ProfileForm(BootstrapFormMixin, forms.ModelForm):

    class Meta:
        model = User

        fields = (
            "first_name",
            "last_name",
            "email",
            "profile_picture",
            "phone_number",
            "bio",
            "job_title",
            "organization",
            "location",
            "leaderboard_visible",
        )

        widgets = {
            "bio": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Tell us a little about yourself...",
            }),

            "profile_picture": forms.FileInput(attrs={
                "accept": "image/jpeg,image/png,image/webp",
            }),

            "phone_number": forms.TextInput(attrs={
                "placeholder": "Enter your phone number",
            }),

            "job_title": forms.TextInput(attrs={
                "placeholder": "e.g. Cybersecurity Student",
            }),

            "organization": forms.TextInput(attrs={
                "placeholder": "e.g. University or Company",
            }),

            "location": forms.TextInput(attrs={
                "placeholder": "e.g. Dhaka, Bangladesh",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for name, field in self.fields.items():
            field.required = name not in (
                "leaderboard_visible",
                "profile_picture",
                "bio",
                "phone_number",
                "job_title",
                "organization",
                "location",
            )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(
            email__iexact=email
        ).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(
                "Another account already uses this email."
            )

        return email


class AdminUserForm(ProfileForm):

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "email",
            "role",
            "is_active",
        )

    def __init__(self, *args, editing_self=False, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["is_active"].required = False

        if editing_self:
            self.fields["role"].disabled = True
            self.fields["is_active"].disabled = True
