import logging

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from assessments.models import QuizAttempt
from common.decorators import admin_required
from courses.models import Course
from .models import Certificate
from .services import eligible_attempt, issue_certificate, render_into

log = logging.getLogger(__name__)


@admin_required
def certificate_list(request):
    q = request.GET.get("q", "").strip()
    course_id = request.GET.get("course", "")
    qs = Certificate.objects.select_related("user", "course", "quiz_attempt")
    if q:
        qs = qs.filter(Q(certificate_id__icontains=q) | Q(user__username__icontains=q) | Q(user__email__icontains=q)
                       | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
    if course_id.isdigit():
        qs = qs.filter(course_id=int(course_id))
    page = Paginator(qs.order_by("-issue_date"), 20).get_page(request.GET.get("page"))
    have = set(Certificate.objects.values_list("user_id", "course_id"))
    pending, seen = [], set()
    for a in (QuizAttempt.objects.filter(is_passed=True).select_related("user", "quiz__course")
              .order_by("-submitted_at")):
        key = (a.user_id, a.quiz.course_id)
        if key in have or key in seen:
            continue
        seen.add(key)
        if eligible_attempt(a.user, a.quiz.course)[0]:
            pending.append(a)
    return render(request, "manage/certificate_list.html", {
        "page": page, "q": q, "course_id": course_id, "pending": pending,
        "courses": Course.objects.filter(certificates__isnull=False).distinct().order_by("title")})


@admin_required
@require_POST
def certificate_issue(request, attempt_pk):
    attempt = get_object_or_404(QuizAttempt.objects.select_related("user", "quiz__course"), pk=attempt_pk,
                                is_passed=True)
    try:
        cert = issue_certificate(attempt, request=request)
        messages.success(request, f"Certificate {cert.certificate_id} issued to {attempt.user.display_name}.")
    except PermissionError as exc:
        messages.error(request, str(exc))
    except Exception:
        log.exception("Manual certificate issue failed")
        messages.error(request, "Certificate generation failed. See the server log.")
    return redirect("certificates:manage_list")


@admin_required
@require_POST
def certificate_regenerate(request, pk):
    cert = get_object_or_404(Certificate, pk=pk)
    render_into(cert, request)
    messages.success(request, f"PDF for {cert.certificate_id} regenerated (ID and issue date unchanged).")
    return redirect("certificates:manage_list")
