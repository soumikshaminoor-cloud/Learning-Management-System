from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.contrib.auth import get_user_model

from common.decorators import admin_required
from enrollments.services import progress_summary_for_users
from . import services
from .forms import AddMembersForm, AssignmentForm, GroupForm
from .models import Assignment, TrainingGroup

User = get_user_model()


@admin_required
def group_list(request):
    groups = TrainingGroup.objects.annotate(member_count=Count("members", distinct=True),
                                            assignment_count=Count("assignments", distinct=True)).order_by("name")
    return render(request, "manage/group_list.html", {"groups": Paginator(groups, 20).get_page(request.GET.get("page"))})


@admin_required
def group_create(request):
    form = GroupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        group = form.save(commit=False)
        group.created_by = request.user
        group.save()
        messages.success(request, "Group created. Add learners and assign courses.")
        return redirect("groups:detail", pk=group.pk)
    return render(request, "manage/group_form.html", {"form": form, "group": None})


@admin_required
def group_edit(request, pk):
    group = get_object_or_404(TrainingGroup, pk=pk)
    form = GroupForm(request.POST or None, instance=group)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Group updated.")
        return redirect("groups:detail", pk=group.pk)
    return render(request, "manage/group_form.html", {"form": form, "group": group})


@admin_required
def group_detail(request, pk):
    group = get_object_or_404(TrainingGroup, pk=pk)
    members = list(group.members.order_by("first_name", "last_name", "username"))
    summary = progress_summary_for_users([m.pk for m in members])
    for m in members:
        m.summary = summary[m.pk]
    assignments = []
    for a in group.assignments.select_related("course"):
        rows = services.assignment_progress(a)
        a.rows = rows
        a.completed = sum(1 for r in rows if r.status == "completed")
        a.rate = round(a.completed * 100 / len(rows)) if rows else 0
        assignments.append(a)
    return render(request, "manage/group_detail.html", {
        "group": group, "members": members, "assignments": assignments,
        "add_form": AddMembersForm(group=group), "assign_form": AssignmentForm(group=group)})


@admin_required
@require_POST
def group_add_members(request, pk):
    group = get_object_or_404(TrainingGroup, pk=pk)
    form = AddMembersForm(request.POST, group=group)
    if form.is_valid():
        n = services.add_members(group, form.cleaned_data["users"])
        messages.success(request, f"Added {n} learner(s).")
    else:
        messages.error(request, "Select at least one learner to add.")
    return redirect("groups:detail", pk=pk)


@admin_required
@require_POST
def group_remove_member(request, pk, user_pk):
    group = get_object_or_404(TrainingGroup, pk=pk)
    group.members.remove(get_object_or_404(User, pk=user_pk))
    messages.success(request, "Learner removed from the group (their enrollments are unchanged).")
    return redirect("groups:detail", pk=pk)


@admin_required
@require_POST
def assignment_create(request, pk):
    group = get_object_or_404(TrainingGroup, pk=pk)
    form = AssignmentForm(request.POST, group=group)
    if form.is_valid():
        services.create_assignment(group, form.cleaned_data["course"], request.user,
                                   form.cleaned_data["due_date"], form.cleaned_data["note"])
        messages.success(request, "Course assigned to the group; members were enrolled and notified.")
    else:
        for errs in form.errors.values():
            for e in errs:
                messages.error(request, e)
    return redirect("groups:detail", pk=pk)


@admin_required
@require_POST
def assignment_delete(request, pk):
    assignment = get_object_or_404(Assignment, pk=pk)
    group_id = assignment.group_id
    assignment.delete()
    messages.success(request, "Assignment removed (learners stay enrolled).")
    return redirect("groups:detail", pk=group_id)


@admin_required
def group_delete(request, pk):
    group = get_object_or_404(TrainingGroup, pk=pk)
    if request.method == "POST":
        group.delete()
        messages.success(request, "Group deleted.")
        return redirect("groups:list")
    return render(request, "manage/confirm_delete.html", {
        "object_name": f"group “{group.name}”", "cancel_url": "groups:detail", "cancel_args": [pk],
        "extra": "Learners stay enrolled in any courses they were assigned."})
