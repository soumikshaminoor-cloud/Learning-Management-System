from django.contrib.auth import get_user_model
from django.urls import reverse

from common.testutils import LMSTestCase

User = get_user_model()


class AuthTests(LMSTestCase):
    def test_registration_always_creates_a_student(self):
        resp = self.client.post(reverse("accounts:register"), {
            "first_name": "Eve", "last_name": "Hacker", "username": "eve", "email": "Eve@Example.com",
            "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123", "role": "admin", "is_superuser": "on"})
        self.assertRedirects(resp, reverse("dashboard:redirect"), fetch_redirect_response=False)
        user = User.objects.get(username="eve")
        self.assertEqual(user.role, "student")
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.email, "eve@example.com")  # normalised

    def test_duplicate_email_rejected_case_insensitively(self):
        self.make_student("sam")
        resp = self.client.post(reverse("accounts:register"), {
            "first_name": "S", "last_name": "S", "username": "sam2", "email": "SAM@example.com",
            "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="sam2").exists())

    def test_login_with_email_and_role_redirects(self):
        self.make_student("sam"); self.make_admin("boss")
        r = self.client.post(reverse("accounts:login"), {"username": "SAM@example.com", "password": "pass-12345-Aa"})
        self.assertRedirects(r, reverse("dashboard:redirect"), fetch_redirect_response=False)
        self.assertRedirects(self.client.get(reverse("dashboard:redirect")), reverse("dashboard:student"))
        self.client.logout()
        self.client.post(reverse("accounts:login"), {"username": "boss", "password": "pass-12345-Aa"})
        self.assertRedirects(self.client.get(reverse("dashboard:redirect")), reverse("dashboard:admin"))

    def test_login_ignores_offsite_next(self):
        self.make_student("sam")
        r = self.client.post(reverse("accounts:login") + "?next=https://evil.example/", {
            "username": "sam", "password": "pass-12345-Aa"})
        self.assertEqual(r.url, reverse("dashboard:redirect"))

    def test_deactivated_user_cannot_log_in(self):
        self.make_student("sam", is_active=False)
        r = self.client.post(reverse("accounts:login"), {"username": "sam", "password": "pass-12345-Aa"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_superuser_is_admin_role(self):
        su = User.objects.create_superuser("root", "root@example.com", "pass-12345-Aa")
        self.assertTrue(su.is_lms_admin)


class RoleAccessTests(LMSTestCase):
    ADMIN_URLS = ["dashboard:admin", "accounts:user_list", "courses:manage_list", "enrollments:manage_list",
                  "assessments:manage_list", "assessments:manage_results", "certificates:manage_list",
                  "dashboard:reports", "groups:list", "engagement:glossary_manage"]

    def test_anonymous_is_sent_to_login(self):
        for name in self.ADMIN_URLS + ["dashboard:student", "enrollments:my_courses", "certificates:mine"]:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302, name)
            self.assertIn(reverse("accounts:login"), r.url, name)

    def test_student_gets_403_on_every_admin_page(self):
        self.client.force_login(self.make_student())
        for name in self.ADMIN_URLS:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_admin_pages_render_for_admin(self):
        self.client.force_login(self.make_admin())
        for name in self.ADMIN_URLS:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_admin_cannot_deactivate_self_and_can_deactivate_others(self):
        admin, sam = self.make_admin(), self.make_student()
        self.client.force_login(admin)
        self.client.post(reverse("accounts:user_toggle_active", args=[admin.pk]))
        admin.refresh_from_db(); self.assertTrue(admin.is_active)
        self.client.post(reverse("accounts:user_toggle_active", args=[sam.pk]))
        sam.refresh_from_db(); self.assertFalse(sam.is_active)

    def test_student_cannot_toggle_users(self):
        sam, other = self.make_student(), self.make_student("kim")
        self.client.force_login(sam)
        self.assertEqual(self.client.post(reverse("accounts:user_toggle_active", args=[other.pk])).status_code, 403)
