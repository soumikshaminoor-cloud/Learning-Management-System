import os
import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.text import Truncator, slugify
from django.core.validators import URLValidator

from common.storage import get_private_storage
from common.validators import (
    validate_resource_file,
    validate_thumbnail,
    validate_video_file,
)


def thumbnail_path(instance, filename):
    return f"course_thumbnails/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"


def lesson_resource_path(instance, filename):
    return f"lesson_resources/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"

def lesson_video_path(instance, filename):
    return f"lesson_videos/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"

def material_path(instance, filename):
    return f"course_materials/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"


class CourseQuerySet(models.QuerySet):
    def available(self):
        """Courses learners may see: published and not archived."""
        return self.filter(is_published=True, is_archived=False)


class Course(models.Model):
    class Category(models.TextChoices):
        FUNDAMENTALS = "fundamentals", "Security Fundamentals"
        PHISHING = "phishing", "Phishing & Social Engineering"
        PASSWORDS = "passwords", "Passwords & Authentication"
        DATA = "data", "Data Protection & Privacy"
        NETWORK = "network", "Network & Device Security"
        WORKPLACE = "workplace", "Workplace & Remote Security"
        INCIDENT = "incident", "Incident Response"
        OTHER = "other", "Other"

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    short_description = models.CharField(max_length=200, blank=True, help_text="One-line summary shown on course cards.")
    description = models.TextField()
    thumbnail = models.ImageField(upload_to=thumbnail_path, blank=True, validators=[validate_thumbnail])
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.FUNDAMENTALS, db_index=True)
    duration = models.PositiveIntegerField(default=30, help_text="Estimated duration in minutes.")
    learning_objectives = models.TextField(blank=True, help_text="One objective per line.")
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="instructed_courses", limit_choices_to={"role": "admin"})
    is_published = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    enforce_lesson_order = models.BooleanField(
        default=True,
        help_text="Learners must complete required lessons in order."
    )

    # Optional password protection for course enrollment
    enrollment_password_hash = models.CharField(
        max_length=256,
        blank=True,
        default="",
        editable=False,
        help_text="Hashed password required for course enrollment."
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CourseQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["is_published", "is_archived"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:200] or "course"
            slug, n = base, 2
            while Course.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("courses:detail", args=[self.slug])

    @property
    def is_available(self):
        return self.is_published and not self.is_archived

    @property
    def summary(self):
        return self.short_description or Truncator(self.description).chars(140)

    @property
    def objectives_list(self):
        return [line.strip() for line in self.learning_objectives.splitlines() if line.strip()]

    @property
    def instructor_name(self):
        return self.instructor.display_name if self.instructor_id else "DLMS Instructor"


class Lesson(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="lessons")
    title = models.CharField(max_length=200)
    description = models.CharField(max_length=300, blank=True)
    content = models.TextField(blank=True, help_text="Plain text. Blank lines start new paragraphs.")
    video_url = models.URLField(blank=True, validators=[URLValidator(schemes=["http", "https"])],
                                help_text="YouTube, Vimeo or a direct .mp4/.webm link.")
    video_file = models.FileField(
    upload_to=lesson_video_path,
    storage=get_private_storage,
    blank=True,
    validators=[validate_video_file],
    help_text="Upload an MP4 or WebM lesson video (maximum 500 MB)."
    )
    resource_file = models.FileField(upload_to=lesson_resource_path, storage=get_private_storage, blank=True,
                                     validators=[validate_resource_file])
    order = models.PositiveIntegerField(default=1)
    is_required = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]
        indexes = [models.Index(fields=["course", "order"])]

    def __str__(self):
        return f"{self.course.title} · {self.order}. {self.title}"


class CourseMaterial(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="materials")
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to=material_path, storage=get_private_storage, validators=[validate_resource_file])
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title
