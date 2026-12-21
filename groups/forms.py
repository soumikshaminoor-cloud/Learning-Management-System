from django import forms
from django.contrib.auth import get_user_model

from common.forms import BootstrapFormMixin
from courses.models import Course
from .models import Assignment, TrainingGroup

User = get_user_model()


class GroupForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = TrainingGroup
        fields = ["name", "description"]


class AddMembersForm(BootstrapFormMixin, forms.Form):
    users = forms.ModelMultipleChoiceField(queryset=User.objects.none(), label="Add learners",
                                           widget=forms.SelectMultiple(attrs={"size": 8}))

    def __init__(self, *args, group, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["users"].queryset = User.objects.filter(role=User.Role.STUDENT, is_active=True) \
            .exclude(training_groups=group).order_by("first_name", "last_name", "username")
        self.fields["users"].label_from_instance = lambda u: f"{u.display_name} ({u.email})"


class AssignmentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ["course", "due_date", "note"]
        widgets = {"due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, group, **kwargs):
        super().__init__(*args, **kwargs)
        self.group = group
        self.fields["course"].queryset = Course.objects.filter(is_archived=False).exclude(assignments__group=group) \
            .order_by("title")

    def clean_due_date(self):
        from django.utils import timezone
        due = self.cleaned_data.get("due_date")
        if due and due < timezone.localdate():
            raise forms.ValidationError("The due date cannot be in the past.")
        return due
