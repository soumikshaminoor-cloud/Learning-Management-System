import secrets
from datetime import datetime

from django.conf import settings
from django.db import models
from django.utils import timezone

from common.storage import get_private_storage

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid transcription errors


def generate_certificate_id():
    year = datetime.now().year
    while True:
        cid = f"{settings.PLATFORM_SHORT_NAME}-{year}-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if not Certificate.objects.filter(certificate_id=cid).exists():
            return cid


def certificate_path(instance, filename):
    return f"certificates/{instance.certificate_id}.pdf"


class Certificate(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="certificates")
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="certificates")
    quiz_attempt = models.OneToOneField("assessments.QuizAttempt", on_delete=models.PROTECT,
                                        related_name="certificate")
    certificate_id = models.CharField(max_length=40, unique=True, default=generate_certificate_id, editable=False)
    issue_date = models.DateTimeField(default=timezone.now)
    pdf_file = models.FileField(upload_to=certificate_path, storage=get_private_storage, blank=True)

    class Meta:
        ordering = ["-issue_date"]
        constraints = [models.UniqueConstraint(fields=["user", "course"], name="one_certificate_per_user_course")]

    def __str__(self):
        return self.certificate_id
