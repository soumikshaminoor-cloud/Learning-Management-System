"""Helpers shared by the test-suite."""
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from assessments.models import AnswerOption, Question, Quiz
from courses.models import Course, Lesson

User = get_user_model()
PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def pdf_upload(name="notes.pdf", content=PDF_BYTES):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


class LMSTestCase(TestCase):
    """TestCase with temp media folders and quick factories."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.mkdtemp(prefix="dlms-test-")
        cls._override = override_settings(MEDIA_ROOT=cls._tmp + "/media", PRIVATE_MEDIA_ROOT=cls._tmp + "/private",
                                          SITE_URL="https://lms.test")
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._tmp, ignore_errors=True)

    # --- factories ---
    def make_admin(self, username="boss", **kw):
        return User.objects.create_user(username=username, email=f"{username}@example.com", password="pass-12345-Aa",
                                        first_name="Ada", last_name="Admin", role=User.Role.ADMIN, **kw)

    def make_student(self, username="sam", **kw):
        return User.objects.create_user(username=username, email=f"{username}@example.com", password="pass-12345-Aa",
                                        first_name=username.title(), last_name="Learner", **kw)

    def make_course(self, lessons=2, published=True, quiz=True, questions=3, passing=60, attempts=2, time_limit=0,
                    title="Phishing Basics", enforce_order=True, admin=None):
        course = Course.objects.create(title=title, description="Learn to spot phishing.", duration=45,
                                       is_published=published, enforce_lesson_order=enforce_order, instructor=admin)
        for i in range(1, lessons + 1):
            Lesson.objects.create(course=course, title=f"Lesson {i}", content=f"Body {i}", order=i)
        if quiz:
            q = Quiz.objects.create(course=course, title="Final quiz", passing_percentage=passing,
                                    maximum_attempts=attempts, time_limit=time_limit, is_published=True)
            for n in range(1, questions + 1):
                question = Question.objects.create(quiz=q, question_text=f"Question {n}?", order=n, marks=1)
                AnswerOption.objects.create(question=question, option_text=f"right {n}", is_correct=True, order=1)
                AnswerOption.objects.create(question=question, option_text=f"wrong {n}", is_correct=False, order=2)
        return course

    def complete_all_lessons(self, user, course):
        from enrollments.services import complete_lesson
        for lesson in course.lessons.all():
            complete_lesson(user, lesson)

    def answers(self, attempt_quiz, correct=True, only=None):
        """POST payload answering every question right (or wrong)."""
        data = {}
        for i, q in enumerate(attempt_quiz.questions.prefetch_related("options")):
            if only is not None and i >= only:
                break
            opt = next(o for o in q.options.all() if o.is_correct == correct)
            data[f"question_{q.id}"] = str(opt.id)
        return data
