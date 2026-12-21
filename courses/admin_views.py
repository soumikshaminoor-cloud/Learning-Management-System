from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from common.decorators import admin_required
from enrollments.models import Enrollment
from enrollments.services import annotate_enrollments
from .forms import CourseForm, LessonForm, MaterialForm
from .models import Course, CourseMaterial, Lesson


@admin_required
def course_list(request):
    q = request.GET.get("q", "").strip()
    state = request.GET.get("state", "active")
    qs = Course.objects.annotate(lesson_count=Count("lessons", distinct=True),
                                 enrollment_count=Count("enrollments", distinct=True))
    if state == "archived":
        qs = qs.filter(is_archived=True)
    elif state == "published":
        qs = qs.filter(is_published=True, is_archived=False)
    elif state == "draft":
        qs = qs.filter(is_published=False, is_archived=False)
    elif state == "active":
        qs = qs.filter(is_archived=False)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
    page = Paginator(qs.select_related("instructor").order_by("-created_at", "-pk"), 12).get_page(request.GET.get("page"))
    return render(request, "manage/course_list.html", {"page": page, "q": q, "state": state})


@admin_required
def course_create(request):
    form = CourseForm(request.POST or None, request.FILES or None, initial={"instructor": request.user})
    if request.method == "POST" and form.is_valid():
        course = form.save()
        messages.success(request, "Course created. Now add its lessons.")
        return redirect("courses:manage_detail", pk=course.pk)
    return render(request, "manage/course_form.html", {"form": form, "course": None})


@admin_required
def course_edit(request, pk):
    course = get_object_or_404(Course, pk=pk)
    form = CourseForm(request.POST or None, request.FILES or None, instance=course)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Course updated.")
        return redirect("courses:manage_detail", pk=course.pk)
    return render(request, "manage/course_form.html", {"form": form, "course": course})


@admin_required
def course_manage(request, pk):
    course = get_object_or_404(Course.objects.select_related("instructor"), pk=pk)
    lessons = list(course.lessons.all())
    quiz = getattr(course, "quiz", None)
    enrollments = annotate_enrollments(Enrollment.objects.filter(course=course).select_related("user")
                                       .order_by("-enrolled_at"))
    return render(request, "manage/course_manage.html", {
        "course": course, "lessons": lessons, "materials": course.materials.all(), "quiz": quiz,
        "enrollments": enrollments, "material_form": MaterialForm(),
    })


@admin_required
@require_POST
def course_toggle_publish(request, pk):
    course = get_object_or_404(Course, pk=pk)
    if course.is_archived:
        messages.error(request, "Restore the course before publishing it.")
    elif not course.is_published and not course.lessons.exists():
        messages.error(request, "Add at least one lesson before publishing this course.")
    else:
        course.is_published = not course.is_published
        course.save(update_fields=["is_published", "updated_at"])
        messages.success(request, f"Course {'published' if course.is_published else 'unpublished'}.")
    return redirect("courses:manage_detail", pk=pk)


@admin_required
@require_POST
def course_archive(request, pk):
    course = get_object_or_404(Course, pk=pk)
    course.is_archived = not course.is_archived
    if course.is_archived:
        course.is_published = False
    course.save(update_fields=["is_archived", "is_published", "updated_at"])
    messages.success(request, "Course archived." if course.is_archived else "Course restored (still unpublished).")
    return redirect("courses:manage_list")


@admin_required
def course_delete(request, pk):
    course = get_object_or_404(Course.objects.annotate(n=Count("enrollments")), pk=pk)
    if request.method == "POST":
        if course.n:
            messages.error(request, "This course has enrollments and cannot be deleted. Archive it instead.")
            return redirect("courses:manage_detail", pk=pk)
        course.delete()
        messages.success(request, "Course deleted.")
        return redirect("courses:manage_list")
    return render(request, "manage/confirm_delete.html", {
        "object_name": f"course “{course.title}”", "cancel_url": "courses:manage_detail", "cancel_args": [pk],
        "blocked": bool(course.n),
        "extra": "This course has enrollments. Archive it instead of deleting." if course.n else
                 "All of its lessons, materials and quiz will be deleted permanently."})


# ---- lessons -------------------------------------------------------------
def _renumber(course):
    for i, lesson in enumerate(course.lessons.all(), start=1):
        if lesson.order != i:
            Lesson.objects.filter(pk=lesson.pk).update(order=i)


@admin_required
def lesson_create(request, course_pk):
    course = get_object_or_404(Course, pk=course_pk)
    next_order = (course.lessons.aggregate(m=Max("order"))["m"] or 0) + 1
    form = LessonForm(request.POST or None, request.FILES or None, initial={"order": next_order})
    if request.method == "POST" and form.is_valid():
        lesson = form.save(commit=False)
        lesson.course = course
        lesson.save()
        _renumber(course)
        messages.success(request, "Lesson added.")
        return redirect("courses:manage_detail", pk=course.pk)
    return render(request, "manage/lesson_form.html", {"form": form, "course": course, "lesson": None})


@admin_required
def lesson_edit(request, pk):
    lesson = get_object_or_404(Lesson.objects.select_related("course"), pk=pk)
    form = LessonForm(request.POST or None, request.FILES or None, instance=lesson)
    if request.method == "POST" and form.is_valid():
        form.save()
        _renumber(lesson.course)
        messages.success(request, "Lesson updated.")
        return redirect("courses:manage_detail", pk=lesson.course_id)
    return render(request, "manage/lesson_form.html", {"form": form, "course": lesson.course, "lesson": lesson})


@admin_required
def lesson_delete(request, pk):
    lesson = get_object_or_404(Lesson.objects.select_related("course"), pk=pk)
    course = lesson.course
    if request.method == "POST":
        lesson.delete()
        _renumber(course)
        if course.is_published and not course.lessons.exists():
            course.is_published = False
            course.save(update_fields=["is_published", "updated_at"])
            messages.warning(request, "Course unpublished because it has no lessons left.")
        messages.success(request, "Lesson deleted.")
        return redirect("courses:manage_detail", pk=course.pk)
    return render(request, "manage/confirm_delete.html", {
        "object_name": f"lesson “{lesson.title}”", "cancel_url": "courses:manage_detail", "cancel_args": [course.pk],
        "extra": "Learners' completion records for this lesson will be removed too."})


@admin_required
@require_POST
def lesson_move(request, pk, direction):
    lesson = get_object_or_404(Lesson, pk=pk)
    if direction not in {"up", "down"}:
        raise Http404
    with transaction.atomic():
        _renumber(lesson.course)
        lesson.refresh_from_db()
        target_order = lesson.order - 1 if direction == "up" else lesson.order + 1
        other = Lesson.objects.filter(course=lesson.course, order=target_order).first()
        if other:
            Lesson.objects.filter(pk=other.pk).update(order=lesson.order)
            Lesson.objects.filter(pk=lesson.pk).update(order=target_order)
    return redirect("courses:manage_detail", pk=lesson.course_id)


# ---- materials -----------------------------------------------------------
@admin_required
@require_POST
def material_create(request, course_pk):
    course = get_object_or_404(Course, pk=course_pk)
    form = MaterialForm(request.POST, request.FILES)
    if form.is_valid():
        material = form.save(commit=False)
        material.course = course
        material.save()
        messages.success(request, "Material uploaded.")
    else:
        for errs in form.errors.values():
            for e in errs:
                messages.error(request, e)
    return redirect("courses:manage_detail", pk=course.pk)


@admin_required
@require_POST
def material_delete(request, pk):
    material = get_object_or_404(CourseMaterial, pk=pk)
    course_id = material.course_id
    material.file.delete(save=False)
    material.delete()
    messages.success(request, "Material removed.")
    return redirect("courses:manage_detail", pk=course_id)
