from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from assessments import services
from assessments.models import AnswerOption, Question, QuizAttempt
from certificates.models import Certificate
from common.testutils import LMSTestCase
from enrollments.models import Enrollment
from enrollments.services import enroll_user


class QuizFlowBase(LMSTestCase):
    def setUp(self):
        self.sam = self.make_student()
        self.course = self.make_course(lessons=2, questions=4, passing=75, attempts=2)
        self.quiz = self.course.quiz
        enroll_user(self.sam, self.course)
        self.client.force_login(self.sam)

    def start(self):
        r = self.client.post(reverse("assessments:start", args=[self.course.slug]))
        return r


class QuizAccessTests(QuizFlowBase):
    def test_quiz_locked_until_required_lessons_done(self):
        r = self.start()
        self.assertRedirects(r, reverse("assessments:instructions", args=[self.course.slug]), fetch_redirect_response=False)
        self.assertFalse(QuizAttempt.objects.exists())
        page = self.client.get(reverse("assessments:instructions", args=[self.course.slug]))
        self.assertContains(page, "Complete all required lessons")
        self.assertNotContains(page, "Start quiz")

    def test_unpublished_quiz_is_not_reachable(self):
        self.complete_all_lessons(self.sam, self.course)
        self.quiz.is_published = False; self.quiz.save()
        self.assertEqual(self.client.get(reverse("assessments:instructions", args=[self.course.slug])).status_code, 404)

    def test_quiz_page_never_leaks_correct_answers(self):
        self.complete_all_lessons(self.sam, self.course)
        r = self.start()
        page = self.client.get(r.url)
        html = page.content.decode()
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("is_correct", html); self.assertNotIn("correct", html.lower().replace("incorrect", ""))
        # every option is rendered identically: nothing distinguishes the right one in markup
        right = AnswerOption.objects.filter(is_correct=True).first()
        self.assertIn(f'value="{right.id}"><span>{right.option_text}</span>', html)
        wrong = AnswerOption.objects.filter(question=right.question, is_correct=False).first()
        self.assertIn(f'value="{wrong.id}"><span>{wrong.option_text}</span>', html)

    def test_other_learner_cannot_open_or_submit_my_attempt(self):
        self.complete_all_lessons(self.sam, self.course)
        url = self.start().url
        kim = self.make_student("kim"); self.client.force_login(kim)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {}).status_code, 404)


class QuizGradingTests(QuizFlowBase):
    def setUp(self):
        super().setUp(); self.complete_all_lessons(self.sam, self.course)

    def test_fail_then_retry_then_pass_issues_one_certificate(self):
        url = self.start().url
        self.client.post(url, self.answers(self.quiz, correct=False))
        a1 = QuizAttempt.objects.get(attempt_number=1)
        self.assertEqual((a1.percentage, a1.is_passed), (0, False))
        self.assertFalse(Certificate.objects.exists())
        self.assertEqual(Enrollment.objects.get().status, "in_progress")

        url = self.start().url
        r = self.client.post(url, self.answers(self.quiz, correct=True))
        a2 = QuizAttempt.objects.get(attempt_number=2)
        self.assertRedirects(r, reverse("assessments:result", args=[a2.pk]))
        self.assertEqual((a2.obtained_marks, a2.total_marks, float(a2.percentage), a2.is_passed), (4, 4, 100.0, True))
        self.assertEqual(Certificate.objects.count(), 1)
        self.assertEqual(Enrollment.objects.get().status, "completed")
        self.assertIsNotNone(Enrollment.objects.get().completed_at)

    def test_attempt_limit_enforced(self):
        for _ in range(2):
            self.client.post(self.start().url, self.answers(self.quiz, correct=False))
        r = self.start()
        self.assertEqual(QuizAttempt.objects.count(), 2)
        self.assertRedirects(r, reverse("assessments:instructions", args=[self.course.slug]), fetch_redirect_response=False)
        ok, reason = services.check_eligibility(self.sam, self.quiz)
        self.assertFalse(ok); self.assertIn("all of your attempts", reason)

    def test_cannot_retake_after_passing(self):
        self.client.post(self.start().url, self.answers(self.quiz, correct=True))
        ok, reason = services.check_eligibility(self.sam, self.quiz)
        self.assertFalse(ok); self.assertIn("already passed", reason)

    def test_pass_mark_boundary_uses_exact_arithmetic(self):
        # 3 of 4 = 75% exactly: passes; 2 of 4 fails
        self.client.post(self.start().url, self.answers(self.quiz, only=2))
        self.assertFalse(QuizAttempt.objects.get(attempt_number=1).is_passed)
        data = self.answers(self.quiz, only=3)
        self.client.post(self.start().url, data)
        a = QuizAttempt.objects.get(attempt_number=2)
        self.assertEqual((a.obtained_marks, a.is_passed), (3, True))

    def test_option_from_another_question_scores_nothing(self):
        url = self.start().url
        q1, q2 = list(self.quiz.questions.all())[:2]
        foreign = q2.options.get(is_correct=True)
        self.client.post(url, {f"question_{q1.id}": str(foreign.id)})
        a = QuizAttempt.objects.get()
        self.assertEqual(a.obtained_marks, 0)
        self.assertIsNone(a.answers.get(question=q1).selected_option)

    def test_resubmitting_a_graded_attempt_does_not_change_the_result(self):
        url = self.start().url
        self.client.post(url, self.answers(self.quiz, correct=False))
        a = QuizAttempt.objects.get()
        again = services.submit_attempt(a.pk, self.sam, self.answers(self.quiz, correct=True))
        self.assertFalse(again.is_passed); self.assertEqual(a.answers.count(), 4)

    def test_unanswered_questions_score_zero(self):
        self.client.post(self.start().url, {})
        a = QuizAttempt.objects.get(); self.assertEqual((a.obtained_marks, a.is_passed), (0, False))

    def test_result_page_hides_correct_answers(self):
        self.client.post(self.start().url, self.answers(self.quiz, correct=False))
        a = QuizAttempt.objects.get()
        html = self.client.get(reverse("assessments:result", args=[a.pk])).content.decode()
        self.assertNotIn("right 1", html)
        self.assertIn("wrong 1", html)

    def test_resume_open_attempt_instead_of_burning_another(self):
        u1 = self.start().url; u2 = self.start().url
        self.assertEqual(u1, u2); self.assertEqual(QuizAttempt.objects.count(), 1)


class QuizTimerTests(LMSTestCase):
    def test_late_submission_scores_zero_and_is_flagged(self):
        sam = self.make_student(); course = self.make_course(time_limit=10, questions=2)
        enroll_user(sam, course); self.complete_all_lessons(sam, course)
        attempt = services.start_attempt(sam, course.quiz)
        QuizAttempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now() - timedelta(minutes=20))
        graded = services.submit_attempt(attempt.pk, sam, self.answers(course.quiz))
        self.assertTrue(graded.timed_out); self.assertEqual(graded.obtained_marks, 0); self.assertFalse(graded.is_passed)

    def test_submission_inside_grace_window_is_accepted(self):
        sam = self.make_student(); course = self.make_course(time_limit=10, questions=2)
        enroll_user(sam, course); self.complete_all_lessons(sam, course)
        attempt = services.start_attempt(sam, course.quiz)
        QuizAttempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now() - timedelta(minutes=10, seconds=5))
        graded = services.submit_attempt(attempt.pk, sam, self.answers(course.quiz))
        self.assertFalse(graded.timed_out); self.assertTrue(graded.is_passed)

    def test_abandoned_expired_attempt_counts_and_new_one_starts(self):
        sam = self.make_student(); course = self.make_course(time_limit=5, questions=2, attempts=3)
        enroll_user(sam, course); self.complete_all_lessons(sam, course)
        old = services.start_attempt(sam, course.quiz)
        QuizAttempt.objects.filter(pk=old.pk).update(started_at=timezone.now() - timedelta(hours=2))
        new = services.start_attempt(sam, course.quiz)
        self.assertNotEqual(old.pk, new.pk); self.assertEqual(new.attempt_number, 2)
        old.refresh_from_db(); self.assertTrue(old.is_submitted)


class QuizAuthoringTests(LMSTestCase):
    def setUp(self):
        self.admin = self.make_admin(); self.client.force_login(self.admin)
        self.course = self.make_course(quiz=False)

    def test_full_authoring_flow_and_publish_validation(self):
        self.client.post(reverse("assessments:manage_edit", args=[self.course.pk]), {
            "title": "Quiz", "description": "Be careful", "passing_percentage": 70, "time_limit": 5, "maximum_attempts": 3})
        quiz = self.course.quiz
        self.client.post(reverse("assessments:manage_publish", args=[quiz.pk]))
        quiz.refresh_from_db(); self.assertFalse(quiz.is_published)  # no questions yet

        add = reverse("assessments:question_add", args=[quiz.pk])
        self.client.post(add, {"question_text": "Is 2+2=4?", "question_type": "tf", "marks": 2, "order": 1, "correct": "true"})
        self.client.post(add, {"question_text": "Pick the safe habit", "question_type": "mcq", "marks": 3, "order": 2,
                               "option_1": "Reuse passwords", "option_2": "Use a password manager", "option_3": "", "correct": "2"})
        self.assertEqual(quiz.question_count, 2); self.assertEqual(quiz.total_marks, 5)
        tf = Question.objects.get(question_type="tf")
        self.assertEqual({o.option_text: o.is_correct for o in tf.options.all()}, {"True": True, "False": False})

        self.client.post(reverse("assessments:manage_publish", args=[quiz.pk]))
        quiz.refresh_from_db(); self.assertTrue(quiz.is_published)

    def test_question_requires_exactly_one_valid_correct_option(self):
        quiz = self.make_course(title="Other").quiz
        add = reverse("assessments:question_add", args=[quiz.pk]); n = quiz.questions.count()
        base = {"question_text": "Q", "question_type": "mcq", "marks": 1, "order": 9}
        self.client.post(add, {**base, "option_1": "a", "option_2": "", "correct": "1"})           # one option only
        self.client.post(add, {**base, "option_1": "a", "option_2": "b", "correct": "3"})           # correct not filled in
        self.client.post(add, {**base, "option_1": "same", "option_2": "SAME", "correct": "1"})     # duplicates
        self.assertEqual(quiz.questions.count(), n)

    def test_editing_a_question_keeps_one_correct_option(self):
        q = self.make_course(title="Edit").quiz.questions.first()
        self.client.post(reverse("assessments:question_edit", args=[q.pk]), {
            "question_text": "Changed", "question_type": "mcq", "marks": 1, "order": 1,
            "option_1": "right 1", "option_2": "wrong 1", "option_3": "third", "correct": "2"})
        self.assertEqual(q.options.filter(is_correct=True).count(), 1)
        self.assertEqual(q.options.get(is_correct=True).option_text, "wrong 1")

    def test_students_cannot_author_quizzes(self):
        self.client.force_login(self.make_student())
        quiz = self.make_course(title="Locked").quiz
        self.assertEqual(self.client.post(reverse("assessments:question_add", args=[quiz.pk]), {}).status_code, 403)
