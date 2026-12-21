"""Enrollment and progress business rules. Views stay thin; all rules live here."""
from collections import defaultdict

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from courses.models import Lesson
from .models import Enrollment, LessonProgress

NOT_STARTED = "Not Started"
IN_PROGRESS = "In Progress"
COMPLETED = "Completed"
AWAITING_QUIZ = "Awaiting Quiz"
QUIZ_PASSED = "Quiz Passed"
CERT_AVAILABLE = "Certificate Available"
UNAVAILABLE = "Unavailable"


# ---------------------------------------------------------------- enrolling
def enroll_user(user, course, assigned_by=None):
    """Create an enrollment once. Returns (enrollment, created). Safe under concurrent requests."""
    try:
        with transaction.atomic():
            enrollment, created = Enrollment.objects.get_or_create(
                user=user, course=course, defaults={"assigned_by": assigned_by})
    except IntegrityError:
        return Enrollment.objects.get(user=user, course=course), False
    if created and assigned_by is not None:
        from engagement.services import on_enrolled_by_admin
        on_enrolled_by_admin(enrollment)
    return enrollment, created


def remove_enrollment(enrollment):
    """Delete an enrollment and the learner's lesson progress for that course.
    Quiz attempts are kept as an audit trail. Refused when a certificate exists."""
    from certificates.models import Certificate
    if Certificate.objects.filter(user=enrollment.user, course=enrollment.course).exists():
        raise ValueError("A certificate has been issued for this enrollment, so it cannot be removed.")
    with transaction.atomic():
        LessonProgress.objects.filter(user=enrollment.user, lesson__course=enrollment.course).delete()
        enrollment.delete()


# ------------------------------------------------------------------ lessons
def completed_lesson_ids(user, course):
    return set(LessonProgress.objects.filter(user=user, lesson__course=course, is_completed=True)
               .values_list("lesson_id", flat=True))


def lesson_is_unlocked(lesson, lessons, completed_ids, enforce_order):
    """A lesson is open if ordering isn't enforced, or every earlier *required* lesson is complete."""
    if not enforce_order:
        return True
    for other in lessons:
        if other.pk == lesson.pk:
            return True
        if other.is_required and other.pk not in completed_ids:
            return False
    return True


def lesson_breakdown(user, course):
    """Ordered lessons with .completed / .unlocked flags for one learner."""
    lessons = list(course.lessons.all())
    done = completed_lesson_ids(user, course)
    for lesson in lessons:
        lesson.completed = lesson.pk in done
        lesson.unlocked = lesson_is_unlocked(lesson, lessons, done, course.enforce_lesson_order)
    return lessons


def required_lessons_completed(user, course):
    required = set(course.lessons.filter(is_required=True).values_list("pk", flat=True))
    if not required:
        return course.lessons.exists()
    return required <= completed_lesson_ids(user, course)


def touch_enrollment(enrollment, lesson=None):
    enrollment.last_accessed_at = timezone.now()
    fields = ["last_accessed_at"]
    if lesson is not None:
        enrollment.last_lesson = lesson
        fields.append("last_lesson")
    enrollment.save(update_fields=fields)


def complete_lesson(user, lesson):
    """Mark a lesson complete (idempotent) and refresh the enrollment."""
    enrollment = Enrollment.objects.get(user=user, course=lesson.course)
    newly_completed = False
    with transaction.atomic():
        progress, _ = LessonProgress.objects.get_or_create(user=user, lesson=lesson)
        if not progress.is_completed:
            progress.is_completed = True
            progress.completed_at = timezone.now()
            progress.save(update_fields=["is_completed", "completed_at"])
            newly_completed = True
        touch_enrollment(enrollment, lesson)
        refresh_enrollment_status(enrollment)
    if newly_completed:
        from engagement.services import on_lesson_completed
        on_lesson_completed(user, lesson)
    return progress


def refresh_enrollment_status(enrollment):
    """Recompute stored status. A course is Completed when all required lessons are done
    and, if a published quiz exists, it has been passed."""
    from assessments.models import Quiz, QuizAttempt
    user, course = enrollment.user, enrollment.course
    lessons_done = required_lessons_completed(user, course)
    any_progress = LessonProgress.objects.filter(user=user, lesson__course=course, is_completed=True).exists()
    has_quiz = Quiz.objects.filter(course=course, is_published=True).exists()
    passed = QuizAttempt.objects.filter(user=user, quiz__course=course, is_passed=True).exists()
    if lessons_done and (not has_quiz or passed):
        new_status = Enrollment.Status.COMPLETED
    elif any_progress:
        new_status = Enrollment.Status.IN_PROGRESS
    else:
        new_status = Enrollment.Status.ENROLLED
    just_completed = (new_status == Enrollment.Status.COMPLETED
                      and enrollment.status != Enrollment.Status.COMPLETED)
    update = {"status": new_status}
    if new_status == Enrollment.Status.COMPLETED:
        update["completed_at"] = enrollment.completed_at or timezone.now()
    else:
        update["completed_at"] = None
    Enrollment.objects.filter(pk=enrollment.pk).update(**update)
    for k, v in update.items():
        setattr(enrollment, k, v)
    if just_completed:
        from engagement.services import on_course_completed
        on_course_completed(user, course)
    return enrollment


# ----------------------------------------------------------------- progress
def percent(done, total):
    return round(done * 100 / total) if total else 0


def annotate_enrollments(enrollments):
    """Attach progress numbers and a display status to a list of enrollments using a fixed
    number of queries (no per-row queries)."""
    from assessments.models import Quiz, QuizAttempt
    from certificates.models import Certificate
    enrollments = list(enrollments)
    if not enrollments:
        return enrollments
    course_ids = {e.course_id for e in enrollments}
    user_ids = {e.user_id for e in enrollments}

    totals = {r["course_id"]: r for r in Lesson.objects.filter(course_id__in=course_ids).values("course_id")
              .annotate(total=Count("id"), required=Count("id", filter=Q(is_required=True)))}
    done = {(r["user_id"], r["lesson__course_id"]): r
            for r in LessonProgress.objects.filter(user_id__in=user_ids, lesson__course_id__in=course_ids,
                                                   is_completed=True)
            .values("user_id", "lesson__course_id")
            .annotate(done=Count("id"), req_done=Count("id", filter=Q(lesson__is_required=True)))}
    quiz_courses = set(Quiz.objects.filter(course_id__in=course_ids, is_published=True)
                       .values_list("course_id", flat=True))
    passed = set(QuizAttempt.objects.filter(user_id__in=user_ids, quiz__course_id__in=course_ids, is_passed=True)
                 .values_list("user_id", "quiz__course_id"))
    certs = {(c.user_id, c.course_id): c for c in Certificate.objects.filter(user_id__in=user_ids,
                                                                              course_id__in=course_ids)}
    for e in enrollments:
        t = totals.get(e.course_id, {"total": 0, "required": 0})
        d = done.get((e.user_id, e.course_id), {"done": 0, "req_done": 0})
        e.total_lessons, e.required_lessons = t["total"], t["required"]
        e.done_lessons, e.remaining_lessons = d["done"], max(t["total"] - d["done"], 0)
        e.percent = percent(d["done"], t["total"])
        e.lessons_finished = t["total"] > 0 and d["req_done"] >= t["required"]
        e.has_quiz = e.course_id in quiz_courses
        e.quiz_passed = (e.user_id, e.course_id) in passed
        e.certificate = certs.get((e.user_id, e.course_id))
        if not e.course.is_available:
            e.display_status = UNAVAILABLE
        elif e.certificate:
            e.display_status = CERT_AVAILABLE
        elif e.quiz_passed:
            e.display_status = QUIZ_PASSED
        elif e.lessons_finished:
            e.display_status = AWAITING_QUIZ if e.has_quiz else COMPLETED
        elif e.done_lessons:
            e.display_status = IN_PROGRESS
        else:
            e.display_status = NOT_STARTED
    return enrollments


def progress_summary_for_users(user_ids):
    """{user_id: {enrolled, completed, percent}} for many users in a handful of queries."""
    result = {uid: {"enrolled": 0, "completed": 0, "total": 0, "done": 0, "percent": 0} for uid in user_ids}
    if not user_ids:
        return result
    rows = list(Enrollment.objects.filter(user_id__in=user_ids).values("user_id", "course_id", "status"))
    course_ids = {r["course_id"] for r in rows}
    totals = dict(Lesson.objects.filter(course_id__in=course_ids).values_list("course_id")
                  .annotate(n=Count("id")))
    done = defaultdict(int)
    for r in LessonProgress.objects.filter(user_id__in=user_ids, is_completed=True, lesson__course_id__in=course_ids) \
            .values("user_id", "lesson__course_id").annotate(n=Count("id")):
        done[(r["user_id"], r["lesson__course_id"])] = r["n"]
    for r in rows:
        s = result[r["user_id"]]
        s["enrolled"] += 1
        s["completed"] += r["status"] == Enrollment.Status.COMPLETED
        s["total"] += totals.get(r["course_id"], 0)
        s["done"] += done[(r["user_id"], r["course_id"])]
    for s in result.values():
        s["percent"] = percent(s["done"], s["total"])
    return result
