from django.urls import reverse

from assessments.services import start_attempt, submit_attempt
from certificates.services import issue_certificate
from common.testutils import LMSTestCase
from engagement import services as eng
from engagement.models import Notification, UserBadge, XPEvent
from enrollments.services import complete_lesson, enroll_user


class XPAndBadgeTests(LMSTestCase):
    def setUp(self):
        self.sam = self.make_student(); self.course = self.make_course(lessons=2, questions=2)
        enroll_user(self.sam, self.course)

    def test_lesson_xp_is_awarded_once_and_first_badge_given(self):
        lesson = self.course.lessons.first()
        complete_lesson(self.sam, lesson); complete_lesson(self.sam, lesson)
        self.assertEqual(eng.total_xp(self.sam), eng.XP_LESSON)
        self.assertTrue(UserBadge.objects.filter(user=self.sam, code="first_lesson").exists())

    def test_quiz_pass_course_completion_and_certificate_rewards(self):
        self.complete_all_lessons(self.sam, self.course)
        a = start_attempt(self.sam, self.course.quiz)
        a = submit_attempt(a.pk, self.sam, self.answers(self.course.quiz))
        issue_certificate(a)
        expected = 2 * eng.XP_LESSON + eng.XP_QUIZ_PASS + eng.XP_QUIZ_EXCELLENT + eng.XP_COURSE_COMPLETE
        self.assertEqual(eng.total_xp(self.sam), expected)
        codes = set(UserBadge.objects.filter(user=self.sam).values_list("code", flat=True))
        self.assertTrue({"first_lesson", "first_pass", "perfect_score", "first_certificate"} <= codes)
        kinds = set(Notification.objects.filter(user=self.sam).values_list("kind", flat=True))
        self.assertTrue({"quiz", "certificate", "badge"} <= kinds)

    def test_failed_attempt_gives_no_quiz_xp(self):
        self.complete_all_lessons(self.sam, self.course)
        a = start_attempt(self.sam, self.course.quiz)
        submit_attempt(a.pk, self.sam, self.answers(self.course.quiz, correct=False))
        self.assertFalse(XPEvent.objects.filter(kind="quiz").exists())

    def test_level_math(self):
        self.assertEqual(eng.level_info(0)["level"], 1)
        self.assertEqual(eng.level_info(250)["level"], 2)
        self.assertEqual(eng.level_info(375)["percent"], 50)


class LeaderboardTests(LMSTestCase):
    def test_ranking_and_opt_out(self):
        a, b, c = self.make_student("a"), self.make_student("b"), self.make_student("c")
        eng.award_xp(a, "x1", 50, "t"); eng.award_xp(b, "x1", 80, "t"); eng.award_xp(c, "x1", 200, "t")
        c.leaderboard_visible = False; c.save()
        self.assertEqual([u.username for u in eng.leaderboard()], ["b", "a"])
        self.assertEqual(eng.rank_of(a), 2); self.assertIsNone(eng.rank_of(c))
        self.client.force_login(a)
        page = self.client.get(reverse("engagement:leaderboard"))
        self.assertContains(page, "B Learner"); self.assertNotContains(page, "C Learner")

    def test_admins_and_inactive_users_are_excluded(self):
        admin = self.make_admin(); eng.award_xp(admin, "x", 999, "t")
        ghost = self.make_student("ghost", is_active=False); eng.award_xp(ghost, "x", 500, "t")
        self.assertEqual(list(eng.leaderboard()), [])


class NotificationTests(LMSTestCase):
    def test_only_owner_can_open_and_open_marks_read(self):
        sam, kim = self.make_student(), self.make_student("kim")
        n = eng.notify(sam, "Hello", "msg", "/dashboard/")
        self.client.force_login(kim)
        self.assertEqual(self.client.get(reverse("engagement:notification_open", args=[n.pk])).status_code, 404)
        self.client.force_login(sam)
        r = self.client.get(reverse("engagement:notification_open", args=[n.pk]))
        self.assertRedirects(r, "/dashboard/", fetch_redirect_response=False)
        n.refresh_from_db(); self.assertTrue(n.is_read)

    def test_offsite_links_are_dropped(self):
        n = eng.notify(self.make_student(), "x", "", "https://evil.example/")
        self.assertEqual(n.link, "")

    def test_dedupe_key_prevents_duplicates(self):
        sam = self.make_student()
        self.assertIsNotNone(eng.notify(sam, "a", dedupe_key="k1")); self.assertIsNone(eng.notify(sam, "a", dedupe_key="k1"))
        self.assertEqual(sam.notifications.count(), 1)

    def test_unread_badge_in_layout_and_read_all(self):
        sam = self.make_student(); eng.notify(sam, "One"); eng.notify(sam, "Two")
        self.client.force_login(sam)
        self.assertContains(self.client.get(reverse("dashboard:student")), "2<span class=\"visually-hidden\"> unread")
        self.client.post(reverse("engagement:notifications_read_all"))
        self.assertEqual(sam.notifications.filter(is_read=False).count(), 0)


class GlossaryTests(LMSTestCase):
    def test_public_search_and_admin_crud(self):
        admin = self.make_admin(); self.client.force_login(admin)
        self.client.post(reverse("engagement:glossary_manage"), {"term": "Phishing", "category": "Attacks", "definition": "Fraudulent messages."})
        self.client.post(reverse("engagement:glossary_manage"), {"term": "MFA", "category": "Auth", "definition": "Multi-factor authentication."})
        self.client.logout()
        page = self.client.get(reverse("engagement:glossary"), {"q": "fraud"})
        self.assertContains(page, "Phishing"); self.assertNotContains(page, "Multi-factor")
        self.assertContains(self.client.get(reverse("engagement:glossary"), {"letter": "m"}), "MFA")
