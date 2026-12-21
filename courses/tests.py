from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from common.testutils import LMSTestCase, pdf_upload
from courses.models import Course, Lesson
from enrollments.services import enroll_user


class CourseVisibilityTests(LMSTestCase):
    def test_unpublished_and_archived_courses_are_hidden_from_learners(self):
        draft = self.make_course(published=False, title="Draft")
        archived = self.make_course(title="Old"); archived.is_archived = True; archived.save()
        self.client.force_login(self.make_student())
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(archived.get_absolute_url()).status_code, 404)
        listing = self.client.get(reverse("courses:list")).content.decode()
        self.assertNotIn("Draft", listing); self.assertNotIn("Old", listing)

    def test_admin_can_preview_unpublished(self):
        draft = self.make_course(published=False)
        self.client.force_login(self.make_admin())
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 200)

    def test_cannot_learn_in_unpublished_course_even_if_enrolled(self):
        course = self.make_course(); sam = self.make_student()
        enroll_user(sam, course)
        course.is_published = False; course.save()
        self.client.force_login(sam)
        self.assertEqual(self.client.get(reverse("enrollments:learn", args=[course.slug])).status_code, 404)

    def test_course_slug_is_unique(self):
        a = self.make_course(title="Same Title"); b = self.make_course(title="Same Title")
        self.assertNotEqual(a.slug, b.slug)


class CourseManagementTests(LMSTestCase):
    def setUp(self):
        self.admin = self.make_admin(); self.client.force_login(self.admin)

    def _course_payload(self, **over):
        data = {"title": "New Course", "short_description": "short", "description": "Long text", "category": "phishing",
                "duration": 30, "learning_objectives": "a\nb", "instructor": self.admin.pk, "enforce_lesson_order": "on"}
        data.update(over)
        return data

    def test_cannot_publish_course_without_lessons(self):
        r = self.client.post(reverse("courses:manage_add"), self._course_payload(is_published="on"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Course.objects.exists())

    def test_create_then_add_lesson_then_publish_toggle(self):
        self.client.post(reverse("courses:manage_add"), self._course_payload())
        course = Course.objects.get()
        self.client.post(reverse("courses:manage_publish", args=[course.pk]))
        course.refresh_from_db(); self.assertFalse(course.is_published)  # no lessons yet
        self.client.post(reverse("courses:lesson_add", args=[course.pk]), {
            "title": "L1", "order": 1, "content": "text", "is_required": "on"})
        self.client.post(reverse("courses:manage_publish", args=[course.pk]))
        course.refresh_from_db(); self.assertTrue(course.is_published)

    def test_lesson_needs_some_content(self):
        course = self.make_course(lessons=0, quiz=False)
        r = self.client.post(reverse("courses:lesson_add", args=[course.pk]), {"title": "Empty", "order": 1})
        self.assertEqual(r.status_code, 200); self.assertEqual(course.lessons.count(), 0)

    def test_lessons_can_be_reordered_and_renumbered_after_delete(self):
        course = self.make_course(lessons=3, quiz=False)
        l1, l2, l3 = course.lessons.all()
        self.client.post(reverse("courses:lesson_move", args=[l3.pk, "up"]))
        self.assertEqual([l.title for l in course.lessons.all()], ["Lesson 1", "Lesson 3", "Lesson 2"])
        self.client.post(reverse("courses:lesson_delete", args=[l1.pk]))
        self.assertEqual([l.order for l in course.lessons.all()], [1, 2])

    def test_delete_blocked_when_enrollments_exist_but_archive_works(self):
        course = self.make_course(); enroll_user(self.make_student(), course)
        self.client.post(reverse("courses:manage_delete", args=[course.pk]))
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())
        self.client.post(reverse("courses:manage_archive", args=[course.pk]))
        course.refresh_from_db(); self.assertTrue(course.is_archived); self.assertFalse(course.is_published)


class UploadSecurityTests(LMSTestCase):
    def setUp(self):
        self.admin = self.make_admin(); self.client.force_login(self.admin)
        self.course = self.make_course(lessons=1, quiz=False)

    def _add_lesson(self, upload):
        return self.client.post(reverse("courses:lesson_add", args=[self.course.pk]), {
            "title": "With file", "order": 2, "content": "x", "resource_file": upload})

    def test_rejects_wrong_extension_and_spoofed_content(self):
        self._add_lesson(SimpleUploadedFile("evil.exe", b"MZ\x90\x00", content_type="application/pdf"))
        self._add_lesson(SimpleUploadedFile("fake.pdf", b"<html><script>alert(1)</script>", content_type="application/pdf"))
        self.assertEqual(self.course.lessons.count(), 1)

    def test_rejects_oversized_file(self):
        big = SimpleUploadedFile("big.pdf", b"%PDF-" + b"0" * (11 * 1024 * 1024))
        self._add_lesson(big)
        self.assertEqual(self.course.lessons.count(), 1)

    def test_rejects_non_image_thumbnail(self):
        r = self.client.post(reverse("courses:manage_edit", args=[self.course.pk]), {
            "title": "T", "description": "d", "category": "other", "duration": 5, "thumbnail": pdf_upload("x.pdf")})
        self.assertEqual(r.status_code, 200)

    def test_accepts_valid_pdf_and_serves_only_to_enrolled_learners(self):
        self._add_lesson(pdf_upload())
        lesson = Lesson.objects.get(title="With file")
        self.assertTrue(lesson.resource_file)
        url = reverse("courses:lesson_resource", args=[lesson.pk])
        enrolled, outsider = self.make_student("in"), self.make_student("out")
        enroll_user(enrolled, self.course)
        self.client.force_login(outsider); self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout(); self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(enrolled)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200); self.assertEqual(b"".join(resp.streaming_content)[:4], b"%PDF")
        self.client.force_login(self.admin); self.assertEqual(self.client.get(url).status_code, 200)

    def test_private_files_have_no_public_url(self):
        self._add_lesson(pdf_upload())
        lesson = Lesson.objects.get(title="With file")
        with self.assertRaises(ValueError):
            lesson.resource_file.url
