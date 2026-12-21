from django.urls import reverse

from certificates.services import issue_certificate
from common.testutils import LMSTestCase
from enrollments.models import Enrollment, LessonProgress
from enrollments.services import (annotate_enrollments, complete_lesson, enroll_user, lesson_breakdown,
                                  remove_enrollment, required_lessons_completed)


class EnrollmentTests(LMSTestCase):
    def setUp(self):
        self.sam = self.make_student(); self.course = self.make_course(lessons=4)

    def test_enroll_via_view_and_no_duplicates(self):
        self.client.force_login(self.sam)
        url = reverse("enrollments:enroll", args=[self.course.slug])
        self.client.post(url); self.client.post(url)
        self.assertEqual(Enrollment.objects.filter(user=self.sam, course=self.course).count(), 1)
        self.assertIsNone(Enrollment.objects.get().assigned_by)

    def test_cannot_enroll_in_unpublished_course(self):
        draft = self.make_course(published=False, title="Hidden")
        self.client.force_login(self.sam)
        self.assertEqual(self.client.post(reverse("enrollments:enroll", args=[draft.slug])).status_code, 404)

    def test_progress_percentage_and_status_flow(self):
        enrollment, _ = enroll_user(self.sam, self.course)
        e = annotate_enrollments([enrollment])[0]
        self.assertEqual((e.percent, e.display_status), (0, "Not Started"))
        lessons = list(self.course.lessons.all())
        complete_lesson(self.sam, lessons[0])
        e = annotate_enrollments([Enrollment.objects.get()])[0]
        self.assertEqual((e.percent, e.display_status), (25, "In Progress"))
        for l in lessons[1:]:
            complete_lesson(self.sam, l)
        e = annotate_enrollments([Enrollment.objects.get()])[0]
        self.assertEqual((e.percent, e.display_status), (100, "Awaiting Quiz"))

    def test_completing_twice_is_idempotent(self):
        enroll_user(self.sam, self.course)
        lesson = self.course.lessons.first()
        complete_lesson(self.sam, lesson); complete_lesson(self.sam, lesson)
        self.assertEqual(LessonProgress.objects.filter(user=self.sam).count(), 1)

    def test_lessons_must_be_completed_in_order(self):
        enroll_user(self.sam, self.course)
        l1, l2, l3, l4 = self.course.lessons.all()
        self.client.force_login(self.sam)
        r = self.client.post(reverse("enrollments:lesson_complete", args=[self.course.slug, l3.pk]))
        self.assertFalse(LessonProgress.objects.exists())
        self.assertEqual(self.client.get(reverse("enrollments:lesson", args=[self.course.slug, l2.pk])).status_code, 302)
        self.client.post(reverse("enrollments:lesson_complete", args=[self.course.slug, l1.pk]))
        self.assertEqual(self.client.get(reverse("enrollments:lesson", args=[self.course.slug, l2.pk])).status_code, 200)

    def test_free_order_when_admin_disables_enforcement(self):
        free = self.make_course(lessons=3, title="Free order", enforce_order=False, quiz=False)
        enroll_user(self.sam, free)
        self.client.force_login(self.sam)
        last = free.lessons.last()
        self.assertEqual(self.client.get(reverse("enrollments:lesson", args=[free.slug, last.pk])).status_code, 200)
        self.assertTrue(all(l.unlocked for l in lesson_breakdown(self.sam, free)))

    def test_optional_lessons_do_not_block_the_quiz(self):
        course = self.make_course(lessons=3, title="Opt")
        last = course.lessons.last(); last.is_required = False; last.save()
        enroll_user(self.sam, course)
        for l in course.lessons.filter(is_required=True):
            complete_lesson(self.sam, l)
        self.assertTrue(required_lessons_completed(self.sam, course))

    def test_student_cannot_open_course_they_are_not_enrolled_in(self):
        self.client.force_login(self.sam)
        self.assertEqual(self.client.get(reverse("enrollments:learn", args=[self.course.slug])).status_code, 404)

    def test_learners_only_see_their_own_courses(self):
        kim = self.make_student("kim"); enroll_user(kim, self.course)
        self.client.force_login(self.sam)
        self.assertNotContains(self.client.get(reverse("enrollments:my_courses")), self.course.title)


class AdminEnrollmentTests(LMSTestCase):
    def test_bulk_assignment_records_assigner_and_skips_existing(self):
        admin = self.make_admin(); a, b, c = (self.make_student(n) for n in ("a", "b", "c"))
        course = self.make_course()
        enroll_user(a, course)
        self.client.force_login(admin)
        self.client.post(reverse("enrollments:manage_assign"), {"course": course.pk, "users": [a.pk, b.pk, c.pk]})
        self.assertEqual(Enrollment.objects.filter(course=course).count(), 3)
        self.assertIsNone(Enrollment.objects.get(user=a).assigned_by)
        self.assertEqual(Enrollment.objects.get(user=b).assigned_by, admin)
        self.assertTrue(b.notifications.filter(kind="assignment").exists())

    def test_removal_deletes_progress_but_not_when_certificate_exists(self):
        admin = self.make_admin(); sam = self.make_student(); course = self.make_course()
        enrollment, _ = enroll_user(sam, course)
        complete_lesson(sam, course.lessons.first())
        self.client.force_login(admin)
        self.client.post(reverse("enrollments:manage_remove", args=[enrollment.pk]))
        self.assertFalse(Enrollment.objects.exists()); self.assertFalse(LessonProgress.objects.exists())

        enrollment, _ = enroll_user(sam, course)
        self.complete_all_lessons(sam, course)
        from assessments.services import start_attempt, submit_attempt
        att = start_attempt(sam, course.quiz)
        att = submit_attempt(att.pk, sam, self.answers(course.quiz))
        issue_certificate(att)
        with self.assertRaises(ValueError):
            remove_enrollment(enrollment)
