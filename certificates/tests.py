import io

from django.urls import reverse

from assessments.services import start_attempt, submit_attempt
from certificates.models import Certificate
from certificates.services import build_pdf, eligible_attempt, issue_certificate
from common.testutils import LMSTestCase
from enrollments.services import enroll_user


class CertificateTests(LMSTestCase):
    def setUp(self):
        self.sam = self.make_student(); self.admin = self.make_admin()
        self.course = self.make_course(admin=self.admin, title="Phishing & Social Engineering — Level 1")
        enroll_user(self.sam, self.course)

    def passing_attempt(self):
        self.complete_all_lessons(self.sam, self.course)
        a = start_attempt(self.sam, self.course.quiz)
        return submit_attempt(a.pk, self.sam, self.answers(self.course.quiz))

    def test_not_issued_without_lessons_or_pass(self):
        self.assertEqual(eligible_attempt(self.sam, self.course)[0], None)
        self.complete_all_lessons(self.sam, self.course)
        self.assertIn("not been passed", eligible_attempt(self.sam, self.course)[1])

    def test_failed_attempt_cannot_get_certificate(self):
        self.complete_all_lessons(self.sam, self.course)
        a = start_attempt(self.sam, self.course.quiz)
        failed = submit_attempt(a.pk, self.sam, self.answers(self.course.quiz, correct=False))
        with self.assertRaises(PermissionError):
            issue_certificate(failed)
        self.assertFalse(Certificate.objects.exists())

    def test_issue_creates_valid_pdf_and_is_idempotent(self):
        attempt = self.passing_attempt()
        c1 = issue_certificate(attempt); c2 = issue_certificate(attempt)
        self.assertEqual(Certificate.objects.count(), 1); self.assertEqual(c1.pk, c2.pk)
        self.assertRegex(c1.certificate_id, r"^DLMS-\d{4}-[A-Z2-9]{8}$")
        data = c1.pdf_file.open("rb").read()
        self.assertTrue(data.startswith(b"%PDF")); self.assertGreater(len(data), 3000)
        self.assertEqual(c1.quiz_attempt, attempt)

    def test_pdf_page_is_landscape_a4_and_handles_long_text(self):
        attempt = self.passing_attempt()
        self.sam.first_name = "Alexandria Maximilian Bartholomew"; self.sam.last_name = "Featherstonehaugh-Cholmondeley"; self.sam.save()
        self.course.title = "An extraordinarily long course title about " + "phishing awareness " * 6; self.course.save()
        cert = issue_certificate(attempt)
        pdf = build_pdf(cert, "https://lms.test/verify/" + cert.certificate_id + "/")
        import re
        m = re.search(rb"/MediaBox \[ 0 0 ([\d.]+) ([\d.]+) \]", pdf)
        self.assertAlmostEqual(float(m.group(1)), 841.89, places=1); self.assertAlmostEqual(float(m.group(2)), 595.28, places=1)

    def test_automatic_issue_on_passing_via_http_and_download_permissions(self):
        self.complete_all_lessons(self.sam, self.course)
        self.client.force_login(self.sam)
        url = self.client.post(reverse("assessments:start", args=[self.course.slug])).url
        self.client.post(url, self.answers(self.course.quiz))
        cert = Certificate.objects.get()
        dl = reverse("certificates:download", args=[cert.certificate_id])
        resp = self.client.get(dl)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertIn("attachment", resp["Content-Disposition"])
        self.assertTrue(b"".join(resp.streaming_content).startswith(b"%PDF"))

        self.client.force_login(self.make_student("kim"))
        self.assertEqual(self.client.get(dl).status_code, 404)           # other learners: not found
        self.client.logout(); self.assertEqual(self.client.get(dl).status_code, 302)
        self.client.force_login(self.admin); self.assertEqual(self.client.get(dl).status_code, 200)

    def test_verification_page(self):
        cert = issue_certificate(self.passing_attempt())
        ok = self.client.get(reverse("certificates:verify", args=[cert.certificate_id]))
        self.assertContains(ok, "This certificate is valid"); self.assertContains(ok, "Level 1")
        ok2 = self.client.get(reverse("certificates:verify_form"), {"certificate_id": cert.certificate_id.lower()})
        self.assertContains(ok2, "This certificate is valid")
        bad = self.client.get(reverse("certificates:verify", args=["DLMS-2026-NOPE0000"]))
        self.assertContains(bad, "No certificate was found"); self.assertNotContains(bad, "valid")

    def test_admin_can_regenerate_and_issue_missing(self):
        attempt = self.passing_attempt(); cert = issue_certificate(attempt)
        self.client.force_login(self.admin)
        before = cert.certificate_id
        self.client.post(reverse("certificates:manage_regenerate", args=[cert.pk]))
        cert.refresh_from_db(); self.assertEqual(cert.certificate_id, before)
        cert.delete()
        self.assertEqual(self.client.get(reverse("certificates:manage_list")).context["pending"], [attempt])
        self.client.post(reverse("certificates:manage_issue", args=[attempt.pk]))
        self.assertEqual(Certificate.objects.count(), 1)

    def test_learner_can_retry_generation_from_certificates_page(self):
        attempt = self.passing_attempt(); Certificate.objects.all().delete()
        self.client.force_login(self.sam)
        self.assertContains(self.client.get(reverse("certificates:mine")), "Generate now")
        self.client.post(reverse("certificates:generate", args=[self.course.pk]))
        self.assertEqual(Certificate.objects.count(), 1)
