from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password

from common.forms import BootstrapFormMixin
from .models import Course, CourseMaterial, Lesson

User = get_user_model()



class CourseForm(BootstrapFormMixin, forms.ModelForm):

    enrollment_password = forms.CharField(
        required=False,
        label="Enrollment Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Set an enrollment password",
            "autocomplete": "new-password",
        }),
        help_text="Leave blank to keep the existing password. "
                  "For a new course, leave blank for open enrollment.",
    )

    clear_enrollment_password = forms.BooleanField(
        required=False,
        label="Remove enrollment password",
    )

    class Meta:
        model = Course
        fields = [
            "title",
            "short_description",
            "description",
            "thumbnail",
            "category",
            "duration",
            "learning_objectives",
            "instructor",
            "enforce_lesson_order",
            "is_published",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "learning_objectives": forms.Textarea(attrs={"rows": 5}),
            "thumbnail": forms.FileInput(attrs={
                "accept": "image/png,image/jpeg,image/webp"
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["instructor"].queryset = User.objects.filter(
            role=User.Role.ADMIN,
            is_active=True
        )

        self.fields["instructor"].label_from_instance = (
            lambda u: u.display_name
        )

        self.fields["duration"].min_value = 1

        if self.instance.pk and self.instance.enrollment_password_hash:
            self.fields["enrollment_password"].help_text = (
                "A password is currently configured. "
                "Enter a new password to replace it, or leave blank "
                "to keep the existing password."
            )

    def clean(self):
        data = super().clean()

        if data.get("is_published"):
            has_lessons = (
                self.instance.pk and self.instance.lessons.exists()
            )

            if not has_lessons:
                self.add_error(
                    "is_published",
                    "Add at least one lesson before publishing this course."
                )

        return data

    def save(self, commit=True):
        course = super().save(commit=False)

        new_password = self.cleaned_data.get("enrollment_password")
        clear_password = self.cleaned_data.get(
            "clear_enrollment_password"
        )

        if clear_password:
            course.enrollment_password_hash = ""

        elif new_password:
            course.enrollment_password_hash = make_password(
                new_password
            )

        if commit:
            course.save()
            self.save_m2m()
        else:
            self.save_m2m = self._save_m2m

        return course



class LessonForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Lesson
        fields = [
            "title",
            "description",
            "order",
            "content",
            "video_url",
            "video_file",
            "resource_file",
            "is_required",
        ]
        widgets = {
            "content": forms.Textarea(attrs={"rows": 10}),
            "resource_file": forms.FileInput(attrs={
                "accept": ".pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt"
            }),
            "video_file": forms.FileInput(attrs={
                "accept": ".mp4,.webm"
            }),
        }

    def clean(self):
        data = super().clean()

        video_url = data.get("video_url")
        video_file = data.get("video_file")
        resource_file = data.get("resource_file")
        content = data.get("content")

        if video_url and video_file:
            raise forms.ValidationError(
                "Please use either an external video URL "
                "or an uploaded video, not both."
            )

        # Check whether an existing file was explicitly cleared.
        video_cleared = (
            self.instance.pk
            and "video_file-clear" in self.data
        )
        resource_cleared = (
            self.instance.pk
            and "resource_file-clear" in self.data
        )

        has_existing_video = (
            self.instance.pk
            and self.instance.video_file
            and not video_cleared
        )
        has_existing_resource = (
            self.instance.pk
            and self.instance.resource_file
            and not resource_cleared
        )

        if not (
            content
            or video_url
            or video_file
            or resource_file
            or has_existing_video
            or has_existing_resource
        ):
            raise forms.ValidationError(
                "A lesson needs text content, a video URL, "
                "an uploaded video or a resource file."
            )

        return data



class MaterialForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = CourseMaterial
        fields = ["title", "file"]
        widgets = {"file": forms.FileInput(attrs={"accept": ".pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt"})}
