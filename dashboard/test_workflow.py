"""The full workflow from the project brief, driven through real HTTP requests (no ORM shortcuts)."""
from django.urls import reverse

from assessments.models import QuizAttempt
from certificates.models import Certificate
from common.testutils import LMSTestCase


class EndToEndWorkflowTest(LMSTestCase):
    def test_complete_course_lifecycle(self):
        admin = self.make_admin()
        self.client.force_login(admin)                                                       # 1. admin logs in
        self.client.post(reverse("courses:manage_add"), {                                    # 2. creates a course
            "title": "Spotting Phishing", "short_description": "Learn to spot it", "description": "Full text",
            "category": "phishing", "duration": 30, "learning_objectives": "Spot red flags\nReport it",
            "instructor": admin.pk, "enforce_lesson_order": "on"})
        from courses.models import Course
        course = Course.objects.get(title="Spotting Phishing")
        for i in (1, 2, 3):                                                                  # 3. adds lessons
            self.client.post(reverse("courses:lesson_add", args=[course.pk]), {
                "title": f"Lesson {i}", "order": i, "content": f"Content {i}", "is_required": "on",
                "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ" if i == 1 else ""})
        self.assertEqual(course.lessons.count(), 3)
        self.client.post(reverse("assessments:manage_edit", args=[course.pk]), {            # 4. creates a quiz
            "title": "Final", "description": "Good luck", "passing_percentage": 70, "time_limit": 0, "maximum_attempts": 2})
        quiz = course.quiz
        add = reverse("assessments:question_add", args=[quiz.pk])                            # 5. questions + answers
        self.client.post(add, {"question_text": "Is a surprise invoice link safe?", "question_type": "tf", "marks": 1, "order": 1, "correct": "false"})
        self.client.post(add, {"question_text": "Best response to a phish?", "question_type": "mcq", "marks": 1, "order": 2,
                               "option_1": "Click it", "option_2": "Report it", "option_3": "Forward to all", "correct": "2"})
        self.client.post(reverse("assessments:manage_publish", args=[quiz.pk]))
        self.client.post(reverse("courses:manage_publish", args=[course.pk]))                # 6. publish the course
        course.refresh_from_db(); quiz.refresh_from_db()
        self.assertTrue(course.is_published and quiz.is_published)
        self.client.logout()

        self.client.post(reverse("accounts:register"), {                                     # 7. learner registers + logs in
            "first_name": "Nadia", "last_name": "Rahman", "username": "nadia", "email": "nadia@example.com",
            "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123"})
        self.assertContains(self.client.get(reverse("courses:list")), "Spotting Phishing")   # 8. browses
        self.client.post(reverse("enrollments:enroll", args=[course.slug]))                  # 9. enrolls
        lessons = list(course.lessons.all())
        first = self.client.get(reverse("enrollments:lesson", args=[course.slug, lessons[0].pk]))  # 10. accesses lessons
        self.assertContains(first, "youtube-nocookie.com/embed/dQw4w9WgXcQ")

        self.assertContains(self.client.get(reverse("assessments:instructions", args=[course.slug])), "Complete all required lessons")
        for lesson in lessons:                                                               # 11-12. complete → progress updates
            self.client.post(reverse("enrollments:lesson_complete", args=[course.slug, lesson.pk]))
        learn = self.client.get(reverse("enrollments:learn", args=[course.slug]))
        self.assertEqual(learn.context["enrollment"].percent, 100)
        self.assertContains(self.client.get(reverse("assessments:instructions", args=[course.slug])), "Start quiz")  # 13

        # 14-16. fail first, then pass
        take = self.client.post(reverse("assessments:start", args=[course.slug])).url
        wrong = {f"question_{q.id}": str(q.options.filter(is_correct=False).first().id) for q in quiz.questions.all()}
        self.client.post(take, wrong)
        self.assertEqual(Certificate.objects.count(), 0)
        take = self.client.post(reverse("assessments:start", args=[course.slug])).url
        right = {f"question_{q.id}": str(q.options.get(is_correct=True).id) for q in quiz.questions.all()}
        result = self.client.post(take, right, follow=True)
        self.assertContains(result, "You passed!")

        cert = Certificate.objects.get()                                                     # 17-18. certificate + download
        pdf = self.client.get(reverse("certificates:download", args=[cert.certificate_id]))
        self.assertTrue(b"".join(pdf.streaming_content).startswith(b"%PDF"))
        self.assertContains(self.client.get(reverse("certificates:mine")), cert.certificate_id)
        self.client.logout()

        self.client.force_login(admin)                                                       # 19. admin reviews everything
        nadia = cert.user
        detail = self.client.get(reverse("accounts:user_detail", args=[nadia.pk]))
        self.assertContains(detail, "Spotting Phishing"); self.assertContains(detail, "Certificate Available")
        self.assertEqual(QuizAttempt.objects.filter(user=nadia).count(), 2)
        self.assertContains(self.client.get(reverse("assessments:manage_results")), "Nadia Rahman")
        self.assertContains(self.client.get(reverse("certificates:manage_list")), cert.certificate_id)
        self.assertContains(self.client.get(reverse("certificates:verify", args=[cert.certificate_id])), "This certificate is valid")
