import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from assessments.models import QuizAttempt
from common.decorators import student_required
from courses.models import Course
from .models import Certificate
from .services import eligible_attempt, issue_certificate

log = logging.getLogger(__name__)


def _pdf_response(certificate, request=None):
    if not certificate.pdf_file or not certificate.pdf_file.storage.exists(certificate.pdf_file.name):
        from .services import render_into
        render_into(certificate, request)  # self-heal a missing file
    return FileResponse(certificate.pdf_file.open("rb"), as_attachment=True,
                        filename=f"{certificate.certificate_id}.pdf", content_type="application/pdf")


@student_required
def my_certificates(request):
    certificates = Certificate.objects.filter(user=request.user).select_related("course", "quiz_attempt")
    have = {c.course_id for c in certificates}
    # Passed the quiz but no certificate (e.g. PDF rendering failed earlier): let the learner retry.
    pending = []
    for a in (QuizAttempt.objects.filter(user=request.user, is_passed=True).exclude(quiz__course_id__in=have)
              .select_related("quiz__course").order_by("-submitted_at")):
        if a.quiz.course_id not in {p.quiz.course_id for p in pending} and eligible_attempt(request.user, a.quiz.course)[0]:
            pending.append(a)
    return render(request, "student/certificates.html", {"certificates": certificates, "pending": pending})


@login_required
def download(request, certificate_id):
    certificate = get_object_or_404(Certificate.objects.select_related("user", "course"),
                                    certificate_id=certificate_id)
    if certificate.user_id != request.user.pk and not request.user.is_lms_admin:
        raise Http404  # don't reveal that the certificate exists
    return _pdf_response(certificate, request)


@student_required
@require_POST
def generate(request, course_pk):
    course = get_object_or_404(Course, pk=course_pk)
    attempt, reason = eligible_attempt(request.user, course)
    if attempt is None:
        messages.error(request, reason)
        return redirect("certificates:mine")
    try:
        issue_certificate(attempt, request=request)
        messages.success(request, "Your certificate is ready.")
    except Exception:
        log.exception("Certificate generation failed")
        messages.error(request, "We could not generate the certificate right now. Please try again later.")
    return redirect("certificates:mine")


def verify(request, certificate_id=None):
    """Public verification page. Shows only what is printed on the certificate."""
    certificate_id = (certificate_id or request.GET.get("certificate_id", "")).strip().upper()
    certificate = None
    if certificate_id:
        certificate = Certificate.objects.select_related("user", "course", "quiz_attempt").filter(
            certificate_id=certificate_id).first()
    return render(request, "certificates/verify.html", {
        "certificate_id": certificate_id, "certificate": certificate, "searched": bool(certificate_id)},
        status=200)
