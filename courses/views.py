import os
import mimetypes
import re
from django.contrib.auth.hashers import check_password
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import (
    FileResponse,
    Http404,
    HttpResponse,
    StreamingHttpResponse,
)
from django.shortcuts import get_object_or_404, render
from django.utils.text import slugify

from enrollments.models import Enrollment
from .models import Course, CourseMaterial, Lesson


def course_list(request):
    qs = Course.objects.available().annotate(lesson_count=Count("lessons", distinct=True)).select_related("instructor")
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(short_description__icontains=q))
    if category in dict(Course.Category.choices):
        qs = qs.filter(category=category)
    page = Paginator(qs.order_by("title"), 9).get_page(request.GET.get("page"))
    enrolled_ids = set()
    if request.user.is_authenticated:
        enrolled_ids = set(Enrollment.objects.filter(user=request.user).values_list("course_id", flat=True))
    return render(request, "public/course_list.html", {
        "page": page, "q": q, "category": category, "categories": Course.Category.choices,
        "enrolled_ids": enrolled_ids})


def course_detail(request, slug):
    course = get_object_or_404(Course.objects.select_related("instructor"), slug=slug)
    is_admin = request.user.is_authenticated and request.user.is_lms_admin
    if not course.is_available and not is_admin:
        raise Http404
    enrollment = None
    if request.user.is_authenticated and not is_admin:
        enrollment = Enrollment.objects.filter(user=request.user, course=course).first()
    lessons = course.lessons.all()
    quiz = getattr(course, "quiz", None)
    return render(request, "public/course_detail.html", {
        "course": course, "lessons": lessons, "enrollment": enrollment,
        "quiz": quiz if quiz and quiz.is_published else None,
        "total_minutes": course.duration})


def _serve_private(field_file, download_name):
    if not field_file:
        raise Http404
    ext = os.path.splitext(field_file.name)[1].lower()
    try:
        handle = field_file.open("rb")
    except FileNotFoundError:
        raise Http404
    return FileResponse(handle, as_attachment=(ext != ".pdf"), filename=f"{slugify(download_name) or 'file'}{ext}")


def _can_access_course(user, course):
    if user.is_lms_admin:
        return True
    return course.is_available and Enrollment.objects.filter(user=user, course=course).exists()


@login_required
def lesson_resource(request, pk):
    lesson = get_object_or_404(Lesson.objects.select_related("course"), pk=pk)
    if not _can_access_course(request.user, lesson.course):
        raise Http404
    return _serve_private(lesson.resource_file, lesson.title)


@login_required
def lesson_video(request, pk):
    lesson = get_object_or_404(
        Lesson.objects.select_related("course"),
        pk=pk
    )

    # Check course access.
    if not _can_access_course(request.user, lesson.course):
        raise Http404

    video = lesson.video_file

    if not video:
        raise Http404

    try:
        video.open("rb")
        file_size = video.size
    except (FileNotFoundError, OSError):
        raise Http404

    content_type, _ = mimetypes.guess_type(video.name)
    content_type = content_type or "application/octet-stream"

    range_header = request.headers.get("Range")
    start = 0
    end = file_size - 1
    status = 200

    if range_header:
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())

        if not match or file_size == 0:
            video.close()
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{file_size}"
            return response

        first, last = match.groups()

        if not first and not last:
            video.close()
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{file_size}"
            return response

        if not first:
            suffix_length = int(last)

            if suffix_length <= 0:
                video.close()
                response = HttpResponse(status=416)
                response["Content-Range"] = f"bytes */{file_size}"
                return response

            start = max(file_size - suffix_length, 0)

        else:
            start = int(first)
            end = min(int(last), file_size - 1) if last else file_size - 1

        if start >= file_size or start > end:
            video.close()
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{file_size}"
            return response

        status = 206

    length = end - start + 1
    video.seek(start)

    def file_iterator():
        remaining = length

        try:
            while remaining > 0:
                chunk = video.read(min(8192, remaining))

                if not chunk:
                    break

                remaining -= len(chunk)
                yield chunk
        finally:
            video.close()

    response = StreamingHttpResponse(
        file_iterator(),
        status=status,
        content_type=content_type,
    )

    response["Accept-Ranges"] = "bytes"
    response["Content-Length"] = str(length)
    response["Content-Disposition"] = (
        f'inline; filename="{os.path.basename(video.name)}"'
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"

    if status == 206:
        response["Content-Range"] = (
            f"bytes {start}-{end}/{file_size}"
        )

    return response


@login_required
def material_download(request, pk):
    material = get_object_or_404(CourseMaterial.objects.select_related("course"), pk=pk)
    if not _can_access_course(request.user, material.course):
        raise Http404
    return _serve_private(material.file, material.title)
