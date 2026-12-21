from django.conf import settings
from django.db import models
from django.db.models import Q


class XPEvent(models.Model):
    """One XP award. `ref_key` makes each award idempotent (e.g. 'lesson:12', 'quiz_pass:5')."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="xp_events")
    kind = models.CharField(max_length=30)
    description = models.CharField(max_length=200, blank=True)
    points = models.PositiveIntegerField()
    ref_key = models.CharField(max_length=80)
    course = models.ForeignKey("courses.Course", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "ref_key"], name="unique_xp_award")]
        indexes = [models.Index(fields=["user", "created_at"])]


class UserBadge(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="badges")
    code = models.CharField(max_length=40)
    awarded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-awarded_at"]
        constraints = [models.UniqueConstraint(fields=["user", "code"], name="unique_user_badge")]


class Notification(models.Model):
    class Kind(models.TextChoices):
        INFO = "info", "Info"
        ASSIGNMENT = "assignment", "Assignment"
        QUIZ = "quiz", "Quiz"
        CERTIFICATE = "certificate", "Certificate"
        BADGE = "badge", "Badge"
        REMINDER = "reminder", "Reminder"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.INFO)
    title = models.CharField(max_length=160)
    message = models.CharField(max_length=300, blank=True)
    link = models.CharField(max_length=200, blank=True, help_text="Site-relative URL only.")
    dedupe_key = models.CharField(max_length=80, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read", "-created_at"])]
        constraints = [models.UniqueConstraint(fields=["user", "dedupe_key"], condition=~Q(dedupe_key=""),
                                               name="unique_notification_dedupe")]


class GlossaryTerm(models.Model):
    term = models.CharField(max_length=120, unique=True)
    definition = models.TextField()
    category = models.CharField(max_length=60, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["term"]

    def __str__(self):
        return self.term
