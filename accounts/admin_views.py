from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from assessments.models import QuizAttempt
from certificates.models import Certificate
from common.decorators import admin_required
from enrollments.models import Enrollment
from enrollments.services import (annotate_enrollments, lesson_breakdown, progress_summary_for_users)

from .forms import AdminUserForm

User = get_user_model()


@admin_required
def user_list(request):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    qs = User.objects.filter(role=User.Role.STUDENT)
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q)
                       | Q(last_name__icontains=q) | (Q(pk=int(q)) if q.isdigit() else Q(pk__in=[])))
    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False)
    page = Paginator(qs.order_by("-date_joined"), 15).get_page(request.GET.get("page"))
    summary = progress_summary_for_users([u.pk for u in page])
    for u in page:
        u.summary = summary.get(u.pk, {"enrolled": 0, "completed": 0, "percent": 0})
    return render(request, "manage/user_list.html", {"page": page, "q": q, "status": status})


@admin_required
def user_detail(request, pk):
    user = get_object_or_404(User, pk=pk)
    enrollments = annotate_enrollments(
        Enrollment.objects.filter(user=user).select_related("course", "assigned_by").order_by("-enrolled_at"))
    for e in enrollments:
        e.lessons = lesson_breakdown(user, e.course)
        e.attempts = list(QuizAttempt.objects.filter(user=user, quiz__course=e.course, submitted_at__isnull=False)
                          .order_by("-submitted_at"))
    certificates = Certificate.objects.filter(user=user).select_related("course")
    total = sum(e.total_lessons for e in enrollments)
    done = sum(e.done_lessons for e in enrollments)
    ctx = {
        "subject": user, "enrollments": enrollments, "certificates": certificates,
        "stats": {
            "enrolled": len(enrollments),
            "completed": sum(1 for e in enrollments if e.status == Enrollment.Status.COMPLETED),
            "in_progress": sum(1 for e in enrollments if e.status != Enrollment.Status.COMPLETED and e.done_lessons),
            "percent": round(done * 100 / total) if total else 0,
        },
    }
    return render(request, "manage/user_detail.html", ctx)


@admin_required
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = AdminUserForm(request.POST or None, instance=user, editing_self=(user.pk == request.user.pk))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "User details updated.")
        return redirect("accounts:user_detail", pk=user.pk)
    return render(request, "manage/user_form.html", {"form": form, "subject": user})


@admin_required
@require_POST
def user_toggle_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You cannot deactivate your own account.")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        messages.success(request, f"{user.display_name} is now {'active' if user.is_active else 'deactivated'}.")
    return redirect(request.POST.get("next") or "accounts:user_list")
