from datetime import timedelta
from math import ceil

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q, Sum


class Quiz(models.Model):
    course = models.OneToOneField("courses.Course", on_delete=models.CASCADE, related_name="quiz")
    title = models.CharField(max_length=200)
    description = models.TextField("Instructions", blank=True)
    passing_percentage = models.PositiveSmallIntegerField(
        default=70, validators=[MinValueValidator(1), MaxValueValidator(100)])
    time_limit = models.PositiveIntegerField(default=0, help_text="Minutes. 0 means no time limit.")
    maximum_attempts = models.PositiveIntegerField(default=3, help_text="0 means unlimited attempts.")
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "quizzes"

    def __str__(self):
        return self.title

    @property
    def total_marks(self):
        return self.questions.aggregate(t=Sum("marks"))["t"] or 0

    @property
    def question_count(self):
        return self.questions.count()

    @property
    def passing_marks(self):
        return ceil(self.total_marks * self.passing_percentage / 100)

    def problems(self):
        """Reasons this quiz cannot be published."""
        issues = []
        questions = list(self.questions.prefetch_related("options"))
        if not questions:
            issues.append("Add at least one question.")
        for q in questions:
            opts = list(q.options.all())
            if len(opts) < 2:
                issues.append(f"Question {q.order} needs at least two answer options.")
            if sum(o.is_correct for o in opts) != 1:
                issues.append(f"Question {q.order} must have exactly one correct answer.")
        return issues


class Question(models.Model):
    class Type(models.TextChoices):
        MCQ = "mcq", "Multiple choice"
        TRUE_FALSE = "tf", "True / False"

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    question_text = models.TextField()
    question_type = models.CharField(max_length=3, choices=Type.choices, default=Type.MCQ)
    marks = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"Q{self.order}: {self.question_text[:60]}"


class AnswerOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    option_text = models.CharField(max_length=300)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["order", "id"]
        constraints = [models.UniqueConstraint(fields=["question"], condition=Q(is_correct=True),
                                               name="one_correct_option_per_question")]

    def __str__(self):
        return self.option_text


class QuizAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts")
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    attempt_number = models.PositiveIntegerField(default=1)
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    total_marks = models.PositiveIntegerField(default=0, help_text="Snapshot of the quiz total at submission.")
    obtained_marks = models.PositiveIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    is_passed = models.BooleanField(default=False)
    timed_out = models.BooleanField(default=False)

    class Meta:
        ordering = ["-started_at"]
        indexes = [models.Index(fields=["user", "quiz"]), models.Index(fields=["quiz", "is_passed"]),
                   models.Index(fields=["submitted_at"])]
        constraints = [
            models.UniqueConstraint(fields=["user", "quiz"], condition=Q(submitted_at__isnull=True),
                                    name="one_open_attempt_per_user_quiz"),
            models.UniqueConstraint(fields=["user", "quiz", "attempt_number"], name="unique_attempt_number"),
        ]

    def __str__(self):
        return f"{self.user} · {self.quiz} · #{self.attempt_number}"

    @property
    def is_submitted(self):
        return self.submitted_at is not None

    @property
    def deadline(self):
        if self.quiz.time_limit:
            return self.started_at + timedelta(minutes=self.quiz.time_limit)
        return None


class UserAnswer(models.Model):
    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="user_answers")
    selected_option = models.ForeignKey(AnswerOption, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+")
    answer_text = models.TextField(blank=True)
    is_correct = models.BooleanField(default=False)
    marks_obtained = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["attempt", "question"], name="one_answer_per_question")]
