"""Render every page for both roles with realistic data to catch template/URL errors early."""
from django.core.management import call_command
from django.urls import reverse

from assessments.models import QuizAttempt
from assessments.services import start_attempt, submit_attempt
from certificates.models import Certificate
from certificates.services import issue_certificate
from common.testutils import LMSTestCase
from courses.models import Course, CourseMaterial
from enrollments.services import complete_lesson, enroll_user
from groups import services as gsvc
from groups.models import TrainingGroup


class PageSmokeTest(LMSTestCase):
    def setUp(self):
        self.admin = self.make_admin(); self.sam = self.make_student("sam"); self.kim = self.make_student("kim")
        call_command("seed_sample_content", verbosity=0)
        self.course = Course.objects.get(title="Phishing Awareness Essentials")
        self.quiz = self.course.quiz
        CourseMaterial.objects.create(course=self.course, title="Cheat sheet", file="course_materials/x.pdf")
        group = TrainingGroup.objects.create(name="Team A"); gsvc.add_members(group, [self.sam, self.kim])
        gsvc.create_assignment(group, self.course, self.admin)
        for l in self.course.lessons.all():
            complete_lesson(self.sam, l)
        self.fail_attempt = submit_attempt(start_attempt(self.sam, self.quiz).pk, self.sam, self.answers(self.quiz, correct=False))
        self.pass_attempt = submit_attempt(start_attempt(self.sam, self.quiz).pk, self.sam, self.answers(self.quiz))
        self.cert = issue_certificate(self.pass_attempt)
        self.open_attempt = start_attempt(self.kim, self.quiz) if False else None
        self.lesson = self.course.lessons.first(); self.group = group
        self.question = self.quiz.questions.first()

    def _check(self, urls):
        for url in urls:
            r = self.client.get(url, follow=True)
            self.assertEqual(r.status_code, 200, url)

    def test_student_pages(self):
        self.client.force_login(self.sam)
        slug = self.course.slug
        self._check([reverse(n) for n in ("dashboard:student", "enrollments:my_courses", "courses:list", "certificates:mine",
                                          "enrollments:history", "engagement:achievements", "engagement:leaderboard",
                                          "engagement:glossary", "engagement:notifications", "accounts:profile",
                                          "accounts:password_change", "dashboard:home", "dashboard:about")]
                    + [reverse("courses:detail", args=[slug]), reverse("enrollments:learn", args=[slug]),
                       reverse("enrollments:lesson", args=[slug, self.lesson.pk]), reverse("assessments:instructions", args=[slug]),
                       reverse("assessments:result", args=[self.pass_attempt.pk]), reverse("assessments:result", args=[self.fail_attempt.pk]),
                       reverse("certificates:verify", args=[self.cert.certificate_id]),
                       reverse("certificates:download", args=[self.cert.certificate_id])])
        for q in ("?status=Completed", "?status=Certificate Available"):
            self._check([reverse("enrollments:my_courses") + q])

    def test_quiz_taking_page_with_timer(self):
        self.client.force_login(self.kim)
        for l in self.course.lessons.all():
            complete_lesson(self.kim, l)
        url = self.client.post(reverse("assessments:start", args=[self.course.slug])).url
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200); self.assertContains(page, 'id="quizTimer"')

    def test_admin_pages(self):
        self.client.force_login(self.admin)
        qz, c = self.quiz, self.course
        self._check([reverse(n) for n in ("dashboard:admin", "dashboard:reports", "accounts:user_list", "courses:manage_list",
                                          "courses:manage_add", "enrollments:manage_list", "enrollments:manage_assign",
                                          "assessments:manage_list", "assessments:manage_results", "certificates:manage_list",
                                          "engagement:glossary_manage", "groups:list", "groups:add", "accounts:profile")]
                    + [reverse("accounts:user_detail", args=[self.sam.pk]), reverse("accounts:user_edit", args=[self.sam.pk]),
                       reverse("courses:manage_detail", args=[c.pk]), reverse("courses:manage_edit", args=[c.pk]),
                       reverse("courses:lesson_add", args=[c.pk]), reverse("courses:lesson_edit", args=[self.lesson.pk]),
                       reverse("courses:lesson_delete", args=[self.lesson.pk]), reverse("courses:manage_delete", args=[c.pk]),
                       reverse("assessments:manage_edit", args=[c.pk]), reverse("assessments:manage_questions", args=[qz.pk]),
                       reverse("assessments:question_add", args=[qz.pk]), reverse("assessments:question_edit", args=[self.question.pk]),
                       reverse("assessments:question_delete", args=[self.question.pk]),
                       reverse("assessments:manage_attempt", args=[self.pass_attempt.pk]),
                       reverse("groups:detail", args=[self.group.pk]), reverse("groups:edit", args=[self.group.pk]),
                       reverse("groups:delete", args=[self.group.pk]), reverse("dashboard:reports_export"),
                       reverse("enrollments:manage_list") + "?q=sam&status=completed",
                       reverse("accounts:user_list") + "?q=sam&status=active", reverse("courses:manage_list") + "?state=all&q=phish"])
        self.assertContains(self.client.get(reverse("dashboard:admin")), "Admin dashboard")

    def test_sample_seed_is_idempotent_and_has_no_fake_activity(self):
        call_command("seed_sample_content", verbosity=0)
        self.assertEqual(Course.objects.count(), 2)
        self.assertEqual(Certificate.objects.count(), 1)       # only the one created by this test
        self.assertEqual(QuizAttempt.objects.count(), 2)
