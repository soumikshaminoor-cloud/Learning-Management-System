from django.urls import reverse

from assessments.services import start_attempt, submit_attempt
from certificates.services import issue_certificate
from common.testutils import LMSTestCase
from enrollments.services import enroll_user


class DashboardTests(LMSTestCase):
    def test_admin_cards_come_from_the_database(self):
        admin = self.make_admin(); a, b = self.make_student("a"), self.make_student("b")
        course = self.make_course(); enroll_user(a, course); enroll_user(b, course)
        self.complete_all_lessons(a, course)
        att = submit_attempt(start_attempt(a, course.quiz).pk, a, self.answers(course.quiz)); issue_certificate(att)
        self.client.force_login(admin)
        cards = self.client.get(reverse("dashboard:admin")).context["cards"]
        self.assertEqual(cards, {"users": 2, "courses": 1, "enrollments": 2, "active": 1, "completed": 1, "certificates": 1})

    def test_empty_system_shows_zeroes_not_fake_data(self):
        self.client.force_login(self.make_admin())
        cards = self.client.get(reverse("dashboard:admin")).context["cards"]
        self.assertEqual(sum(cards.values()), 0)

    def test_student_dashboard_cards_and_privacy(self):
        sam, kim = self.make_student(), self.make_student("kim")
        c1, c2, c3 = self.make_course(title="A"), self.make_course(title="B"), self.make_course(title="C")
        enroll_user(sam, c1); enroll_user(sam, c2); enroll_user(kim, c3)
        self.complete_all_lessons(sam, c1)
        self.client.force_login(sam)
        ctx = self.client.get(reverse("dashboard:student")).context
        self.assertEqual(ctx["cards"]["enrolled"], 2); self.assertEqual(ctx["cards"]["available"], 1)
        self.assertEqual(ctx["cards"]["in_progress"], 1)  # c1 awaiting quiz counts as in progress
        self.assertEqual({e.course.title for e in ctx["enrollments"]}, {"A", "B"})

    def test_admin_is_redirected_away_from_student_dashboard(self):
        self.client.force_login(self.make_admin())
        self.assertRedirects(self.client.get(reverse("dashboard:student")), reverse("dashboard:admin"))

    def test_reports_and_csv_export(self):
        self.client.force_login(self.make_admin())
        self.make_course(title="=cmd|' /C calc'!A0")
        self.assertEqual(self.client.get(reverse("dashboard:reports")).status_code, 200)
        resp = self.client.get(reverse("dashboard:reports_export"))
        body = resp.content.decode()
        self.assertIn("text/csv", resp["Content-Type"]); self.assertIn("'=cmd", body)  # formula injection defused

    def test_public_pages_render_without_login(self):
        self.make_course()
        for name in ("dashboard:home", "dashboard:about", "courses:list", "certificates:verify_form", "engagement:glossary",
                     "accounts:login", "accounts:register", "accounts:password_reset"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get("/nope/").status_code, 404)
