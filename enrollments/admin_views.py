from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from common.decorators import admin_required
from common.forms import BootstrapFormMixin
from courses.models import Course
from . import services
from .models import Enrollment

User = get_user_model()


class AssignForm(BootstrapFormMixin, forms.Form):
    course = forms.ModelChoiceField(queryset=Course.objects.none())
    users = forms.ModelMultipleChoiceField(queryset=User.objects.none(), label="Learners",
                                           widget=forms.SelectMultiple(attrs={"size": 10}),
                                           help_text="Hold Ctrl (⌘ on Mac) to select several learners.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.filter(is_archived=False).order_by("title")
        self.fields["users"].queryset = User.objects.filter(role=User.Role.STUDENT, is_active=True) \
            .order_by("first_name", "last_name", "username")
        self.fields["users"].label_from_instance = lambda u: f"{u.display_name} ({u.email})"


@admin_required
def enrollment_list(request):
    q = request.GET.get("q", "").strip()
    course_id = request.GET.get("course", "")
    status = request.GET.get("status", "")
    qs = Enrollment.objects.select_related("user", "course", "assigned_by")
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(user__email__icontains=q)
                       | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
    if course_id.isdigit():
        qs = qs.filter(course_id=int(course_id))
    if status in Enrollment.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs.order_by("-enrolled_at"), 20).get_page(request.GET.get("page"))
    page.object_list = services.annotate_enrollments(page.object_list)
    return render(request, "manage/enrollment_list.html", {
        "page": page, "q": q, "course_id": course_id, "status": status,
        "courses": Course.objects.order_by("title"), "statuses": Enrollment.Status.choices})


@admin_required
def enrollment_assign(request):
    initial = {}
    if request.GET.get("course", "").isdigit():
        initial["course"] = int(request.GET["course"])
    if request.GET.get("user", "").isdigit():
        initial["users"] = [int(request.GET["user"])]
    form = AssignForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        course = form.cleaned_data["course"]
        created = skipped = 0
        for user in form.cleaned_data["users"]:
            _, was_created = services.enroll_user(user, course, assigned_by=request.user)
            created += was_created
            skipped += not was_created
        messages.success(request, f"Enrolled {created} learner(s) in “{course.title}”."
                         + (f" {skipped} were already enrolled." if skipped else ""))
        return redirect("enrollments:manage_list")
    return render(request, "manage/enrollment_assign.html", {"form": form})


@admin_required
def enrollment_remove(request, pk):
    enrollment = get_object_or_404(Enrollment.objects.select_related("user", "course"), pk=pk)
    if request.method == "POST":
        try:
            services.remove_enrollment(enrollment)
            messages.success(request, "Enrollment removed.")
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect("enrollments:manage_list")
    return render(request, "manage/confirm_delete.html", {
        "object_name": f"{enrollment.user.display_name}’s enrollment in “{enrollment.course.title}”",
        "cancel_url": "enrollments:manage_list", "cancel_args": [],
        "extra": "Their lesson progress for this course will be deleted. Quiz attempts are kept for audit."})
