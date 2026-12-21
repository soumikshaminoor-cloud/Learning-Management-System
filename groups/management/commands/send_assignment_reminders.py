from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from engagement.models import Notification
from engagement.services import notify
from enrollments.models import Enrollment
from groups.models import Assignment


class Command(BaseCommand):
    help = "Notify group members whose assigned course is due soon (or overdue). Run daily from cron."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=3, help="Remind this many days before the due date.")

    def handle(self, *args, **opts):
        today = timezone.localdate()
        sent = 0
        for a in Assignment.objects.filter(due_date__isnull=False,
                                           due_date__lte=today + timedelta(days=opts["days"])).select_related("course", "group"):
            for enrollment in Enrollment.objects.filter(course=a.course, user__in=a.group.members.all(),
                                                        status__in=["enrolled", "in_progress"]).select_related("user"):
                overdue = a.due_date < today
                title = "Course overdue" if overdue else "Course due soon"
                msg = f"“{a.course.title}” {'was due' if overdue else 'is due'} on {a.due_date:%d %b %Y}."
                if notify(enrollment.user, title, msg, f"/learn/{a.course.slug}/", Notification.Kind.REMINDER,
                          dedupe_key=f"reminder:{a.pk}:{a.due_date}:{'late' if overdue else 'soon'}"):
                    sent += 1
        self.stdout.write(self.style.SUCCESS(f"Sent {sent} reminder(s)."))
