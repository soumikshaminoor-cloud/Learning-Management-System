from datetime import timedelta

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from common.testutils import LMSTestCase
from enrollments.models import Enrollment
from groups import services
from groups.models import Assignment, TrainingGroup


class GroupTests(LMSTestCase):
    def setUp(self):
        self.admin = self.make_admin(); self.a, self.b = self.make_student("a"), self.make_student("b")
        self.course = self.make_course(); self.group = TrainingGroup.objects.create(name="Finance team")
        self.client.force_login(self.admin)

    def test_assignment_enrolls_members_and_notifies(self):
        services.add_members(self.group, [self.a, self.b])
        services.create_assignment(self.group, self.course, self.admin, timezone.localdate() + timedelta(days=7))
        self.assertEqual(Enrollment.objects.filter(course=self.course).count(), 2)
        self.assertEqual(Enrollment.objects.get(user=self.a).assigned_by, self.admin)
        self.assertTrue(self.a.notifications.filter(kind="assignment").exists())

    def test_members_added_later_inherit_existing_assignments(self):
        services.create_assignment(self.group, self.course, self.admin)
        services.add_members(self.group, [self.a])
        self.assertTrue(Enrollment.objects.filter(user=self.a, course=self.course).exists())

    def test_due_dates_use_earliest_and_overdue_flag_shows_on_dashboard(self):
        services.add_members(self.group, [self.a])
        yesterday = timezone.localdate() - timedelta(days=1)
        Assignment.objects.create(group=self.group, course=self.course, assigned_by=self.admin, due_date=yesterday)
        Enrollment.objects.get_or_create(user=self.a, course=self.course)
        self.assertEqual(services.due_dates_for_user(self.a), {self.course.pk: yesterday})
        self.client.force_login(self.a)
        self.assertContains(self.client.get(reverse("dashboard:student")), "Overdue since")

    def test_admin_views_end_to_end(self):
        r = self.client.post(reverse("groups:add"), {"name": "Ops", "description": "Operations"})
        g = TrainingGroup.objects.get(name="Ops")
        self.client.post(reverse("groups:add_members", args=[g.pk]), {"users": [self.a.pk, self.b.pk]})
        self.assertEqual(g.members.count(), 2)
        due = (timezone.localdate() + timedelta(days=3)).isoformat()
        self.client.post(reverse("groups:assignment_add", args=[g.pk]), {"course": self.course.pk, "due_date": due, "note": "Q1"})
        self.assertEqual(Enrollment.objects.count(), 2)
        self.assertEqual(self.client.get(reverse("groups:detail", args=[g.pk])).status_code, 200)
        self.client.post(reverse("groups:assignment_add", args=[g.pk]), {"course": self.course.pk})  # duplicate: not offered
        self.assertEqual(g.assignments.count(), 1)
        self.client.post(reverse("groups:remove_member", args=[g.pk, self.a.pk]))
        self.assertEqual(g.members.count(), 1)

    def test_past_due_date_rejected(self):
        past = (timezone.localdate() - timedelta(days=2)).isoformat()
        self.client.post(reverse("groups:assignment_add", args=[self.group.pk]), {"course": self.course.pk, "due_date": past})
        self.assertFalse(Assignment.objects.exists())

    def test_reminder_command_is_idempotent(self):
        services.add_members(self.group, [self.a])
        services.create_assignment(self.group, self.course, self.admin, timezone.localdate() + timedelta(days=2))
        call_command("send_assignment_reminders", "--days", "3", verbosity=0)
        call_command("send_assignment_reminders", "--days", "3", verbosity=0)
        self.assertEqual(self.a.notifications.filter(kind="reminder").count(), 1)

    def test_students_cannot_manage_groups(self):
        self.client.force_login(self.a)
        self.assertEqual(self.client.post(reverse("groups:add"), {"name": "X"}).status_code, 403)
