from django.contrib import messages
from django.contrib.auth.hashers import check_password
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from assessments.models import Quiz, QuizAttempt
from certificates.models import Certificate
from common.decorators import student_required
from courses.models import Course, Lesson
from . import services
from .models import Enrollment, LessonProgress


def _enrollment_or_404(user, slug):
    """Learner access rule: must be enrolled in a published, non-archived course."""
    enrollment = (Enrollment.objects.select_related("course", "course__instructor")
                  .filter(user=user, course__slug=slug).first())
    if enrollment is None or not enrollment.course.is_available:
        raise Http404
    return enrollment


@student_required
@require_POST

@student_required
@require_POST
def enroll(request, slug):
    course = get_object_or_404(
        Course.objects.available(),
        slug=slug
    )

    # Check whether the student is already enrolled.
    # Existing enrollments should not require the password again.
    already_enrolled = Enrollment.objects.filter(
        user=request.user,
        course=course
    ).exists()

    # Verify enrollment password for new enrollments.
    if course.enrollment_password_hash and not already_enrolled:

        entered_password = request.POST.get(
            "enrollment_password", ""
        )

        if not check_password(
            entered_password,
            course.enrollment_password_hash
        ):
            messages.error(
                request,
                "Incorrect enrollment password. Please enter the correct password."
            )
            return redirect(course.get_absolute_url())

    # Use your existing enrollment service.
    enrollment, created = services.enroll_user(
        request.user,
        course
    )

    if created:
        messages.success(
            request,
            f"You are successfully enrolled in “{course.title}”."
        )
    else:
        messages.info(
            request,
            "You are already enrolled in this course."
        )

    return redirect(
        "enrollments:learn",
        slug=course.slug
    )

@student_required
def my_courses(request):
    enrollments = services.annotate_enrollments(
        Enrollment.objects.filter(user=request.user).select_related("course", "course__instructor"))
    status = request.GET.get("status", "")
    if status:
        enrollments = [e for e in enrollments if e.display_status == status]
    return render(request, "student/my_courses.html", {
        "enrollments": enrollments, "status": status,
        "statuses": [services.NOT_STARTED, services.IN_PROGRESS, services.AWAITING_QUIZ, services.COMPLETED,
                     services.QUIZ_PASSED, services.CERT_AVAILABLE]})


@student_required
def learn(request, slug):
    """Course learning page: syllabus with progress, resources and the quiz gate."""
    enrollment = _enrollment_or_404(request.user, slug)
    course = enrollment.course
    services.touch_enrollment(enrollment)
    annotated = services.annotate_enrollments([enrollment])[0]
    lessons = services.lesson_breakdown(request.user, course)
    next_lesson = next((l for l in lessons if not l.completed and l.unlocked), None)
    quiz = Quiz.objects.filter(course=course, is_published=True).first()
    quiz_ready, quiz_reason, attempts = False, "", []
    if quiz:
        from assessments.services import check_eligibility
        quiz_ready, quiz_reason = check_eligibility(request.user, quiz)
        attempts = QuizAttempt.objects.filter(user=request.user, quiz=quiz, submitted_at__isnull=False)
    return render(request, "student/learn.html", {
        "enrollment": annotated, "course": course, "lessons": lessons, "next_lesson": next_lesson,
        "materials": course.materials.all(), "quiz": quiz, "quiz_ready": quiz_ready,
        "quiz_reason": quiz_reason, "attempts": attempts})


@student_required
def lesson_detail(request, slug, pk):
    enrollment = _enrollment_or_404(request.user, slug)
    course = enrollment.course
    lessons = services.lesson_breakdown(request.user, course)
    lesson = next((l for l in lessons if l.pk == pk), None)
    if lesson is None:
        raise Http404
    if not lesson.unlocked:
        messages.warning(request, "Complete the earlier lessons first.")
        return redirect("enrollments:learn", slug=slug)
    services.touch_enrollment(enrollment, lesson)
    idx = lessons.index(lesson)
    return render(request, "student/lesson.html", {
        "course": course, "lesson": lesson, "lessons": lessons,
        "prev_lesson": lessons[idx - 1] if idx else None,
        "next_lesson": lessons[idx + 1] if idx + 1 < len(lessons) else None,
        "paragraphs": [p.strip() for p in lesson.content.replace("\r\n", "\n").split("\n\n") if p.strip()]})


@student_required
@require_POST
def lesson_complete(request, slug, pk):
    enrollment = _enrollment_or_404(request.user, slug)
    course = enrollment.course
    lessons = services.lesson_breakdown(request.user, course)
    lesson = next((l for l in lessons if l.pk == pk), None)
    if lesson is None:
        raise Http404
    if not lesson.unlocked:
        messages.error(request, "You must complete the earlier lessons first.")
        return redirect("enrollments:learn", slug=slug)
    services.complete_lesson(request.user, lesson)
    idx = lessons.index(lesson)
    if services.required_lessons_completed(request.user, course):
        has_quiz = Quiz.objects.filter(course=course, is_published=True).exists()
        messages.success(request, "All required lessons complete! " + (
            "The final quiz is now unlocked." if has_quiz else "Course complete."))
        return redirect("enrollments:learn", slug=slug)
    messages.success(request, "Lesson marked as complete.")
    if idx + 1 < len(lessons):
        return redirect("enrollments:lesson", slug=slug, pk=lessons[idx + 1].pk)
    return redirect("enrollments:learn", slug=slug)


@student_required
def learning_history(request):
    user = request.user
    events = []
    for e in Enrollment.objects.filter(user=user).select_related("course", "assigned_by"):
        label = f"Assigned “{e.course.title}” by {e.assigned_by.display_name}" if e.assigned_by_id \
            else f"Enrolled in “{e.course.title}”"
        events.append((e.enrolled_at, "enroll", "bi-journal-plus", label, ""))
        if e.completed_at:
            events.append((e.completed_at, "done", "bi-trophy", f"Completed “{e.course.title}”", ""))
    for p in LessonProgress.objects.filter(user=user, is_completed=True).select_related("lesson__course"):
        events.append((p.completed_at, "lesson", "bi-check2-circle",
                       f"Completed lesson “{p.lesson.title}”", p.lesson.course.title))
    for a in QuizAttempt.objects.filter(user=user, submitted_at__isnull=False).select_related("quiz__course"):
        events.append((a.submitted_at, "quiz", "bi-patch-question",
                       f"Quiz attempt {a.attempt_number} for “{a.quiz.course.title}”: {a.percentage}% "
                       f"({'passed' if a.is_passed else 'not passed'})", ""))
    for c in Certificate.objects.filter(user=user).select_related("course"):
        events.append((c.issue_date, "cert", "bi-award", f"Certificate issued for “{c.course.title}”", c.certificate_id))
    events = [ev for ev in events if ev[0]]
    events.sort(key=lambda ev: ev[0], reverse=True)
    page = Paginator(events, 20).get_page(request.GET.get("page"))
    return render(request, "student/history.html", {"page": page})
