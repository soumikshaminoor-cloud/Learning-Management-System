import csv
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDay, TruncMonth
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from assessments.models import QuizAttempt
from certificates.models import Certificate
from common.decorators import admin_required, student_required
from courses.models import Course, Lesson
from engagement import services as xp
from engagement.models import Notification
from enrollments.models import Enrollment, LessonProgress
from enrollments.services import annotate_enrollments
from groups.services import due_dates_for_user

User = get_user_model()


def home(request):
    courses = Course.objects.available().annotate(lesson_count=Count("lessons", distinct=True)).order_by("-created_at")[:6]
    stats = {
        "courses": Course.objects.available().count(),
        "learners": User.objects.filter(role=User.Role.STUDENT, is_active=True).count(),
        "certificates": Certificate.objects.count(),
        "lessons": Lesson.objects.filter(course__is_published=True, course__is_archived=False).count(),
    }
    return render(request, "public/home.html", {"courses": courses, "stats": stats})


def about(request):
    return render(request, "public/about.html")


def role_redirect(request):
    if not request.user.is_authenticated:
        return redirect("dashboard:home")
    return redirect("dashboard:admin" if request.user.is_lms_admin else "dashboard:student")


@student_required
def student_dashboard(request):
    user = request.user
    enrollments = annotate_enrollments(
        Enrollment.objects.filter(user=user).select_related("course", "course__instructor")
        .order_by("-last_accessed_at", "-enrolled_at"))
    enrolled_ids = {e.course_id for e in enrollments}
    available = Course.objects.available().exclude(pk__in=enrolled_ids).annotate(
        lesson_count=Count("lessons", distinct=True)).order_by("-created_at")
    certificates = Certificate.objects.filter(user=user).select_related("course")
    total = sum(e.total_lessons for e in enrollments)
    done = sum(e.done_lessons for e in enrollments)
    due = due_dates_for_user(user)
    today = timezone.localdate()
    for e in enrollments:
        e.due_date = due.get(e.course_id)
        e.is_overdue = bool(e.due_date and e.due_date < today and e.display_status not in
                            ("Completed", "Quiz Passed", "Certificate Available"))
    cards = {
        "available": available.count(),
        "enrolled": len(enrollments),
        "in_progress": sum(1 for e in enrollments if e.display_status in ("In Progress", "Awaiting Quiz")),
        "completed": sum(1 for e in enrollments if e.display_status in ("Completed", "Quiz Passed",
                                                                       "Certificate Available")),
        "certificates": certificates.count(),
    }
    xp_total = xp.total_xp(user)
    ctx = {
        "cards": cards, "enrollments": enrollments, "available": available[:6], "certificates": certificates[:5],
        "overall_percent": round(done * 100 / total) if total else 0, "lessons_done": done, "lessons_total": total,
        "recent_courses": [e for e in enrollments if e.last_accessed_at][:4],
        "recent_lessons": LessonProgress.objects.filter(user=user, is_completed=True)
        .select_related("lesson__course").order_by("-completed_at")[:5],
        "recent_quizzes": QuizAttempt.objects.filter(user=user, submitted_at__isnull=False)
        .select_related("quiz__course").order_by("-submitted_at")[:5],
        "level": xp.level_info(xp_total), "rank": xp.rank_of(user),
        "badge_count": user.badges.count(),
        "unread": Notification.objects.filter(user=user, is_read=False)[:3],
        "chart": {"done": done, "remaining": max(total - done, 0)},
    }
    return render(request, "student/dashboard.html", ctx)


@admin_required
def admin_dashboard(request):
    now = timezone.now()
    students = User.objects.filter(role=User.Role.STUDENT)
    active_cutoff = now - timedelta(days=30)
    cards = {
        "users": students.count(),
        "courses": Course.objects.filter(is_archived=False).count(),
        "enrollments": Enrollment.objects.count(),
        "active": Enrollment.objects.filter(last_accessed_at__gte=active_cutoff).values("user").distinct().count(),
        "completed": Enrollment.objects.filter(status=Enrollment.Status.COMPLETED).count(),
        "certificates": Certificate.objects.count(),
    }
    months = []
    cursor = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for _ in range(6):
        months.append(cursor)
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    months.reverse()
    enroll_by_month = {r["m"].strftime("%Y-%m"): r["n"] for r in Enrollment.objects.filter(enrolled_at__gte=months[0])
                       .annotate(m=TruncMonth("enrolled_at")).values("m").annotate(n=Count("id"))}
    top_courses = Course.objects.filter(is_archived=False).annotate(n=Count("enrollments")).order_by("-n")[:6]
    ctx = {
        "cards": cards,
        "chart_enrollments": {"labels": [m.strftime("%b %Y") for m in months],
                              "data": [enroll_by_month.get(m.strftime("%Y-%m"), 0) for m in months]},
        "chart_courses": {"labels": [c.title[:28] for c in top_courses], "data": [c.n for c in top_courses]},
        "chart_status": {
            "labels": ["Not started", "In progress", "Completed"],
            "data": [Enrollment.objects.filter(status="enrolled").count(),
                     Enrollment.objects.filter(status="in_progress").count(),
                     Enrollment.objects.filter(status="completed").count()]},
        "recent_users": students.order_by("-date_joined")[:5],
        "recent_enrollments": Enrollment.objects.select_related("user", "course").order_by("-enrolled_at")[:6],
        "recent_attempts": QuizAttempt.objects.filter(submitted_at__isnull=False)
        .select_related("user", "quiz__course").order_by("-submitted_at")[:6],
        "draft_courses": Course.objects.filter(is_published=False, is_archived=False).count(),
    }
    return render(request, "manage/dashboard.html", ctx)


def _course_report_rows():
    rows = []
    for c in Course.objects.filter(is_archived=False).order_by("title"):
        enrolled = c.enrollments.count()
        completed = c.enrollments.filter(status=Enrollment.Status.COMPLETED).count()
        att = QuizAttempt.objects.filter(quiz__course=c, submitted_at__isnull=False)
        n_att = att.count()
        rows.append({
            "course": c, "enrolled": enrolled, "completed": completed,
            "completion_rate": round(completed * 100 / enrolled) if enrolled else 0,
            "attempts": n_att, "avg_score": att.aggregate(a=Avg("percentage"))["a"],
            "pass_rate": round(att.filter(is_passed=True).count() * 100 / n_att) if n_att else None,
            "certificates": Certificate.objects.filter(course=c).count()})
    return rows


@admin_required
def reports(request):
    now = timezone.now()
    since = now - timedelta(days=30)
    daily = {r["d"].strftime("%Y-%m-%d"): r["n"] for r in LessonProgress.objects.filter(
        is_completed=True, completed_at__gte=since).annotate(d=TruncDay("completed_at")).values("d")
        .annotate(n=Count("id"))}
    days = [(since + timedelta(days=i + 1)).strftime("%Y-%m-%d") for i in range(30)]
    rows = _course_report_rows()
    attempts = QuizAttempt.objects.filter(submitted_at__isnull=False)
    return render(request, "manage/reports.html", {
        "rows": rows,
        "chart_lessons": {"labels": [d[5:] for d in days], "data": [daily.get(d, 0) for d in days]},
        "chart_completion": {"labels": [r["course"].title[:24] for r in rows],
                             "data": [r["completion_rate"] for r in rows]},
        "chart_quiz": {"labels": ["Passed", "Failed"],
                       "data": [attempts.filter(is_passed=True).count(), attempts.filter(is_passed=False).count()]},
        "totals": {"attempts": attempts.count(), "users": User.objects.filter(role="student").count(),
                   "lessons_completed": LessonProgress.objects.filter(is_completed=True).count()}})


@admin_required
def reports_export(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="dlms-course-report.csv"'
    writer = csv.writer(response)
    writer.writerow(["Course", "Enrolled", "Completed", "Completion %", "Quiz attempts", "Average score %",
                     "Pass rate %", "Certificates"])

    def safe(v):  # defuse spreadsheet formula injection from course titles
        v = str(v)
        return "'" + v if v[:1] in "=+-@\t\r" else v

    for r in _course_report_rows():
        writer.writerow([safe(r["course"].title), r["enrolled"], r["completed"], r["completion_rate"], r["attempts"],
                         f"{r['avg_score']:.1f}" if r["avg_score"] is not None else "",
                         r["pass_rate"] if r["pass_rate"] is not None else "", r["certificates"]])
    return response
