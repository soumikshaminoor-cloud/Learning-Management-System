from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from certificates.services import issue_certificate
from common.decorators import student_required
from courses.models import Course
from enrollments.models import Enrollment
from . import services
from .models import Quiz, QuizAttempt

import logging

log = logging.getLogger(__name__)


def _quiz_for_learner(user, slug):
    quiz = Quiz.objects.select_related("course").filter(course__slug=slug, is_published=True).first()
    if quiz is None or not quiz.course.is_available:
        raise Http404
    if not Enrollment.objects.filter(user=user, course=quiz.course).exists():
        raise Http404
    return quiz


@student_required
def quiz_instructions(request, slug):
    quiz = _quiz_for_learner(request.user, slug)
    ok, reason = services.check_eligibility(request.user, quiz)
    open_attempt = QuizAttempt.objects.filter(user=request.user, quiz=quiz, submitted_at__isnull=True).first()
    past = QuizAttempt.objects.filter(user=request.user, quiz=quiz, submitted_at__isnull=False)
    return render(request, "student/quiz_instructions.html", {
        "quiz": quiz, "course": quiz.course, "eligible": ok, "reason": reason, "open_attempt": open_attempt,
        "remaining": services.attempts_remaining(request.user, quiz), "past_attempts": past,
        "total_marks": quiz.total_marks, "question_count": quiz.question_count})


@student_required
@require_POST
def quiz_start(request, slug):
    quiz = _quiz_for_learner(request.user, slug)
    try:
        attempt = services.start_attempt(request.user, quiz)
    except PermissionError as exc:
        messages.error(request, str(exc))
        return redirect("assessments:instructions", slug=slug)
    return redirect("assessments:take", pk=attempt.pk)


@student_required
def quiz_take(request, pk):
    attempt = get_object_or_404(QuizAttempt.objects.select_related("quiz", "quiz__course"),
                                pk=pk, user=request.user)
    quiz = attempt.quiz
    if attempt.is_submitted:
        return redirect("assessments:result", pk=attempt.pk)
    if not quiz.course.is_available or not quiz.is_published:
        raise Http404
    if request.method == "POST":
        attempt = services.submit_attempt(attempt.pk, request.user, request.POST)
        if attempt.timed_out:
            messages.warning(request, "Time ran out before your answers were received.")
        if attempt.is_passed:
            try:
                issue_certificate(attempt, request=request)
            except Exception:  # never lose a passing result because PDF rendering failed
                log.exception("Certificate generation failed for attempt %s", attempt.pk)
                messages.warning(request, "You passed! Your certificate will be available shortly "
                                          "from the Certificates page.")
        return redirect("assessments:result", pk=attempt.pk)
    # NB: is_correct is never sent to the browser; only ids and text.
    questions = quiz.questions.prefetch_related("options")
    return render(request, "student/quiz_take.html", {
        "quiz": quiz, "course": quiz.course, "attempt": attempt, "questions": questions,
        "deadline": attempt.deadline})


@student_required
def quiz_result(request, pk):
    attempt = get_object_or_404(QuizAttempt.objects.select_related("quiz", "quiz__course"),
                                pk=pk, user=request.user)
    if not attempt.is_submitted:
        return redirect("assessments:take", pk=attempt.pk)
    quiz = attempt.quiz
    answers = list(attempt.answers.select_related("question", "selected_option").order_by("question__order"))
    from certificates.models import Certificate
    certificate = Certificate.objects.filter(user=request.user, course=quiz.course).first()
    ok, _ = services.check_eligibility(request.user, quiz)
    return render(request, "student/quiz_result.html", {
        "attempt": attempt, "quiz": quiz, "course": quiz.course, "answers": answers,
        "certificate": certificate, "can_retry": ok and not attempt.is_passed,
        "remaining": services.attempts_remaining(request.user, quiz),
        "required_marks": quiz.passing_marks})
