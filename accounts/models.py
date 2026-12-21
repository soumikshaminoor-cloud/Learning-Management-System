
from uuid import uuid4
from pathlib import Path

from django.contrib.auth.models import AbstractUser
from django.db import models

from common.validators import validate_profile_picture


def profile_picture_path(instance, filename):
    extension = Path(filename).suffix.lower()
    return f"profile_pictures/{uuid4().hex}{extension}"


class User(AbstractUser):

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        STUDENT = "student", "Student"

    email = models.EmailField("email address", unique=True)

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )

    leaderboard_visible = models.BooleanField(
        "Show me on the leaderboard",
        default=True,
        help_text=(
            "Untick to keep your name off the public leaderboard "
            "(you still earn XP)."
        ),
    )

    # Profile Information
    profile_picture = models.ImageField(
        upload_to=profile_picture_path,
        blank=True,
        null=True,
        validators=[validate_profile_picture],
    )

    phone_number = models.CharField(
        max_length=20,
        blank=True,
    )

    bio = models.TextField(
        max_length=500,
        blank=True,
    )

    job_title = models.CharField(
        max_length=100,
        blank=True,
    )

    organization = models.CharField(
        max_length=150,
        blank=True,
    )

    location = models.CharField(
        max_length=150,
        blank=True,
    )

    REQUIRED_FIELDS = ["email", "first_name", "last_name"]

    class Meta:
        ordering = ["-date_joined"]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()

        if self.is_superuser:
            self.role = self.Role.ADMIN

        super().save(*args, **kwargs)

    @property
    def is_lms_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    def __str__(self):
        return self.display_name
