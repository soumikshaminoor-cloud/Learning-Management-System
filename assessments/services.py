"""Quiz rules. Grading happens only here, on the server."""
from datetime import timedelta
from decimal import ROUND_HALF_DOWN, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from enrollments.models import Enrollment
from enrollments.services import refresh_enrollment_status, required_lessons_completed
from .models import Quiz, QuizAttempt, UserAnswer


def attempts_used(user, quiz):
    return QuizAttempt.objects.filter(user=user, quiz=quiz).count()


def check_eligibility(user, quiz):
    """Returns (ok, reason). `reason` explains why not, in learner-friendly words."""
    course = quiz.course
    if not course.is_available:
        return False, "This course is not currently available."
    if not quiz.is_published or not quiz.questions.exists():
        return False, "The quiz has not been published yet."
    if not Enrollment.objects.filter(user=user, course=course).exists():
        return False, "You are not enrolled in this course."
    if not required_lessons_completed(user, course):
        return False, "Complete all required lessons to unlock the quiz."
    if QuizAttempt.objects.filter(user=user, quiz=quiz, is_passed=True).exists():
        return False, "You have already passed this quiz."
    if QuizAttempt.objects.filter(user=user, quiz=quiz, submitted_at__isnull=True).exists():
        return True, ""  # an attempt is in progress; it can be resumed
    if quiz.maximum_attempts and attempts_used(user, quiz) >= quiz.maximum_attempts:
        return False, "You have used all of your attempts for this quiz."
    return True, ""


def attempts_remaining(user, quiz):
    if not quiz.maximum_attempts:
        return None
    return max(quiz.maximum_attempts - attempts_used(user, quiz), 0)


def _expired(attempt, now=None):
    deadline = attempt.deadline
    return bool(deadline and (now or timezone.now()) > deadline + timedelta(seconds=settings.QUIZ_SUBMIT_GRACE_SECONDS))


def start_attempt(user, quiz):
    """Create (or resume) the learner's open attempt. Serialised per enrollment to stop
    parallel requests from exceeding the attempt limit."""
    ok, reason = check_eligibility(user, quiz)
    if not ok:
        raise PermissionError(reason)
    with transaction.atomic():
        Enrollment.objects.select_for_update().get(user=user, course=quiz.course)
        open_attempt = QuizAttempt.objects.filter(user=user, quiz=quiz, submitted_at__isnull=True).first()
        if open_attempt:
            if not _expired(open_attempt):
                return open_attempt
            grade_attempt(open_attempt, {})  # abandoned past the deadline: counts as a used attempt
            ok, reason = check_eligibility(user, quiz)
            if not ok:
                raise PermissionError(reason)
        number = attempts_used(user, quiz) + 1
        return QuizAttempt.objects.create(user=user, quiz=quiz, attempt_number=number)


def grade_attempt(attempt, posted, late=False):
    """Grade `posted` (a mapping like request.POST) and persist the result.
    The caller must hold a lock on the attempt row (see submit_attempt)."""
    quiz = attempt.quiz
    questions = list(quiz.questions.prefetch_related("options"))
    answers, total, obtained = [], 0, 0
    for q in questions:
        total += q.marks
        raw = None if late else posted.get(f"question_{q.id}")
        chosen = next((o for o in q.options.all() if str(o.id) == str(raw)), None)  # must belong to this question
        correct = bool(chosen and chosen.is_correct)
        marks = q.marks if correct else 0
        obtained += marks
        answers.append(UserAnswer(attempt=attempt, question=q, selected_option=chosen,
                                  is_correct=correct, marks_obtained=marks))
    UserAnswer.objects.bulk_create(answers)
    attempt.total_marks = total
    attempt.obtained_marks = obtained
    attempt.percentage = (Decimal(obtained) * 100 / Decimal(total)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_DOWN) if total else Decimal("0.00")
    # integer comparison avoids rounding a 69.996% score up to a pass
    attempt.is_passed = bool(total) and obtained * 100 >= quiz.passing_percentage * total
    attempt.timed_out = late
    attempt.submitted_at = timezone.now()
    attempt.save()
    if attempt.is_passed:
        enrollment = Enrollment.objects.filter(user=attempt.user, course=quiz.course).first()
        if enrollment:
            refresh_enrollment_status(enrollment)
    from engagement.services import on_quiz_submitted
    on_quiz_submitted(attempt)
    return attempt


def submit_attempt(attempt_id, user, posted):
    """Idempotent submit: a second call returns the already-graded attempt."""
    with transaction.atomic():
        attempt = (QuizAttempt.objects.select_for_update().select_related("quiz", "quiz__course")
                   .get(pk=attempt_id, user=user))
        if attempt.is_submitted:
            return attempt
        return grade_attempt(attempt, posted, late=_expired(attempt))
