"""XP, badges and notifications. Every award is idempotent so retries never double-count."""
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce

from .models import Notification, UserBadge, XPEvent

XP_LESSON = 10
XP_QUIZ_PASS = 50
XP_QUIZ_EXCELLENT = 25      # extra, for a score of 90% or more
XP_COURSE_COMPLETE = 100
XP_PER_LEVEL = 250

BADGES = {
    "first_lesson": ("First Steps", "Completed your first lesson.", "bi-flag"),
    "first_pass": ("Quiz Passer", "Passed your first final quiz.", "bi-patch-check"),
    "perfect_score": ("Perfect Score", "Scored 100% on a final quiz.", "bi-bullseye"),
    "first_certificate": ("Certified", "Earned your first certificate.", "bi-award"),
    "champion": ("Security Champion", "Earned three certificates.", "bi-trophy"),
    "dedicated": ("Dedicated Learner", "Completed 10 lessons.", "bi-lightning-charge"),
}


def notify(user, title, message="", link="", kind=Notification.Kind.INFO, dedupe_key=""):
    """Create a notification; with a dedupe_key the same notice is never created twice."""
    if link and not link.startswith("/"):
        link = ""
    try:
        with transaction.atomic():
            return Notification.objects.create(user=user, title=title[:160], message=message[:300], link=link,
                                               kind=kind, dedupe_key=dedupe_key)
    except IntegrityError:
        return None


def award_xp(user, ref_key, points, kind, description="", course=None):
    try:
        with transaction.atomic():
            XPEvent.objects.create(user=user, ref_key=ref_key, points=points, kind=kind,
                                   description=description[:200], course=course)
        return True
    except IntegrityError:
        return False


def award_badge(user, code):
    try:
        with transaction.atomic():
            UserBadge.objects.create(user=user, code=code)
    except IntegrityError:
        return False
    name = BADGES[code][0]
    notify(user, f"Badge earned: {name}", BADGES[code][1], "/achievements/", Notification.Kind.BADGE)
    return True


def total_xp(user):
    return XPEvent.objects.filter(user=user).aggregate(t=Coalesce(Sum("points"), 0))["t"]


def level_info(xp):
    level = xp // XP_PER_LEVEL + 1
    into = xp % XP_PER_LEVEL
    return {"xp": xp, "level": level, "into": into, "next_at": XP_PER_LEVEL,
            "percent": round(into * 100 / XP_PER_LEVEL)}


# ------------------------------------------------------------- event hooks
def on_enrolled_by_admin(enrollment):
    notify(enrollment.user, "New course assigned", f"You have been enrolled in “{enrollment.course.title}”.",
           f"/learn/{enrollment.course.slug}/", Notification.Kind.ASSIGNMENT)


def on_lesson_completed(user, lesson):
    if award_xp(user, f"lesson:{lesson.pk}", XP_LESSON, "lesson", f"Completed lesson “{lesson.title}”",
                lesson.course):
        done = XPEvent.objects.filter(user=user, kind="lesson").count()
        if done >= 1:
            award_badge(user, "first_lesson")
        if done >= 10:
            award_badge(user, "dedicated")


def on_quiz_submitted(attempt):
    course = attempt.quiz.course
    verdict = "passed" if attempt.is_passed else "not passed"
    notify(attempt.user, f"Quiz result: {verdict}",
           f"{course.title} · attempt {attempt.attempt_number} · {attempt.percentage}%",
           f"/quiz/attempt/{attempt.pk}/result/", Notification.Kind.QUIZ)
    if not attempt.is_passed:
        return
    if award_xp(attempt.user, f"quiz_pass:{course.pk}", XP_QUIZ_PASS, "quiz", f"Passed the quiz for “{course.title}”",
                course):
        if attempt.percentage >= 90:
            award_xp(attempt.user, f"quiz_excellent:{course.pk}", XP_QUIZ_EXCELLENT, "quiz",
                     f"Scored {attempt.percentage:.0f}% on “{course.title}”", course)
    award_badge(attempt.user, "first_pass")
    if attempt.percentage >= 100:
        award_badge(attempt.user, "perfect_score")


def on_course_completed(user, course):
    award_xp(user, f"course:{course.pk}", XP_COURSE_COMPLETE, "course", f"Completed “{course.title}”", course)


def on_certificate_issued(certificate):
    user = certificate.user
    notify(user, "Certificate issued", f"Your certificate for “{certificate.course.title}” is ready.",
           "/certificates/", Notification.Kind.CERTIFICATE)
    award_badge(user, "first_certificate")
    if user.certificates.count() >= 3:
        award_badge(user, "champion")


# -------------------------------------------------------------- leaderboard
def leaderboard(limit=20):
    User = get_user_model()
    return (User.objects.filter(role=User.Role.STUDENT, is_active=True, leaderboard_visible=True)
            .annotate(xp=Coalesce(Sum("xp_events__points"), 0), badge_count=Count("badges", distinct=True))
            .filter(xp__gt=0).order_by("-xp", "date_joined")[:limit])


def rank_of(user):
    """1-based rank among visible learners with XP; None if the user is hidden or has no XP."""
    User = get_user_model()
    if not user.leaderboard_visible or user.role != User.Role.STUDENT:
        return None
    mine = total_xp(user)
    if not mine:
        return None
    higher = (User.objects.filter(role=User.Role.STUDENT, is_active=True, leaderboard_visible=True)
              .annotate(xp=Coalesce(Sum("xp_events__points"), 0)).filter(xp__gt=mine).count())
    return higher + 1
