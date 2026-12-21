from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from common.decorators import admin_required
from courses.models import Course
from .forms import MAX_OPTIONS, QuestionForm, QuizForm
from .models import Question, Quiz, QuizAttempt


@admin_required
def quiz_list(request):
    courses = Course.objects.filter(is_archived=False).select_related("quiz").annotate(
        question_count=Count("quiz__questions", distinct=True),
        attempt_count=Count("quiz__attempts", filter=Q(quiz__attempts__submitted_at__isnull=False), distinct=True),
    ).order_by("title")
    return render(request, "manage/quiz_list.html", {"courses": courses})


@admin_required
def quiz_edit(request, course_pk):
    course = get_object_or_404(Course, pk=course_pk)
    quiz = Quiz.objects.filter(course=course).first()
    form = QuizForm(request.POST or None, instance=quiz,
                    initial={} if quiz else {"title": f"{course.title} — Final Quiz"})
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.course = course
        obj.save()
        messages.success(request, "Quiz saved." if quiz else "Quiz created. Now add questions.")
        return redirect("assessments:manage_questions", pk=obj.pk)
    return render(request, "manage/quiz_form.html", {"form": form, "course": course, "quiz": quiz})


@admin_required
def question_list(request, pk):
    quiz = get_object_or_404(Quiz.objects.select_related("course"), pk=pk)
    questions = quiz.questions.prefetch_related("options")
    return render(request, "manage/question_list.html", {
        "quiz": quiz, "course": quiz.course, "questions": questions, "problems": quiz.problems(),
        "total_marks": quiz.total_marks})


@admin_required
def question_edit(request, quiz_pk=None, pk=None):
    if pk:
        question = get_object_or_404(Question.objects.select_related("quiz__course"), pk=pk)
        quiz = question.quiz
    else:
        question, quiz = None, get_object_or_404(Quiz.objects.select_related("course"), pk=quiz_pk)
    nxt = (quiz.questions.aggregate(m=Max("order"))["m"] or 0) + 1
    form = QuestionForm(request.POST or None, instance=question, initial={} if question else {"order": nxt})
    if request.method == "POST" and form.is_valid():
        form.save_with_options(quiz)
        if quiz.is_published and quiz.problems():
            quiz.is_published = False
            quiz.save(update_fields=["is_published"])
        messages.success(request, "Question saved.")
        if "save_add" in request.POST:
            return redirect("assessments:question_add", quiz_pk=quiz.pk)
        return redirect("assessments:manage_questions", pk=quiz.pk)
    return render(request, "manage/question_form.html", {
        "form": form, "quiz": quiz, "course": quiz.course, "question": question, "max_options": MAX_OPTIONS})


@admin_required
def question_delete(request, pk):
    question = get_object_or_404(Question.objects.select_related("quiz__course"), pk=pk)
    quiz = question.quiz
    if request.method == "POST":
        question.delete()
        if quiz.is_published and quiz.problems():
            quiz.is_published = False
            quiz.save(update_fields=["is_published"])
            messages.warning(request, "Quiz unpublished because it no longer has any valid questions.")
        messages.success(request, "Question deleted.")
        return redirect("assessments:manage_questions", pk=quiz.pk)
    has_answers = question.user_answers.exists()
    return render(request, "manage/confirm_delete.html", {
        "object_name": f"question “{question.question_text[:60]}”", "cancel_url": "assessments:manage_questions",
        "cancel_args": [quiz.pk],
        "extra": "Learners have already answered this question; their stored answers for it will be removed."
                 if has_answers else ""})


@admin_required
@require_POST
def quiz_toggle_publish(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    if quiz.is_published:
        quiz.is_published = False
        messages.success(request, "Quiz unpublished.")
    else:
        problems = quiz.problems()
        if problems:
            messages.error(request, "Cannot publish: " + " ".join(problems))
            return redirect("assessments:manage_questions", pk=pk)
        quiz.is_published = True
        messages.success(request, "Quiz published.")
    quiz.save(update_fields=["is_published"])
    return redirect("assessments:manage_questions", pk=pk)


@admin_required
def results_list(request):
    q = request.GET.get("q", "").strip()
    course_id = request.GET.get("course", "")
    outcome = request.GET.get("outcome", "")
    qs = QuizAttempt.objects.filter(submitted_at__isnull=False).select_related("user", "quiz__course")
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(user__email__icontains=q)
                       | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
    if course_id.isdigit():
        qs = qs.filter(quiz__course_id=int(course_id))
    if outcome == "passed":
        qs = qs.filter(is_passed=True)
    elif outcome == "failed":
        qs = qs.filter(is_passed=False)
    page = Paginator(qs.order_by("-submitted_at"), 20).get_page(request.GET.get("page"))
    return render(request, "manage/quiz_results.html", {
        "page": page, "q": q, "course_id": course_id, "outcome": outcome,
        "courses": Course.objects.filter(quiz__isnull=False).order_by("title")})


@admin_required
def attempt_detail(request, pk):
    attempt = get_object_or_404(QuizAttempt.objects.select_related("user", "quiz__course"), pk=pk,
                                submitted_at__isnull=False)
    answers = attempt.answers.select_related("question", "selected_option").prefetch_related("question__options") \
        .order_by("question__order")
    return render(request, "manage/attempt_detail.html", {"attempt": attempt, "answers": answers})
