from django import forms
from django.db import transaction

from common.forms import BootstrapFormMixin
from .models import AnswerOption, Question, Quiz

MAX_OPTIONS = 6


class QuizForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Quiz
        fields = ["title", "description", "passing_percentage", "time_limit", "maximum_attempts", "is_published"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_is_published(self):
        publish = self.cleaned_data["is_published"]
        if publish and self.instance.pk:
            problems = self.instance.problems()
            if problems:
                raise forms.ValidationError("Cannot publish yet: " + " ".join(problems))
        elif publish:
            raise forms.ValidationError("Save the quiz and add questions before publishing it.")
        return publish


class QuestionForm(BootstrapFormMixin, forms.ModelForm):
    """Question plus its answer options. MCQ uses option_1..option_6 and `correct` = 1..6;
    True/False ignores the text boxes and uses `correct` = true|false."""

    correct = forms.CharField(required=True, widget=forms.HiddenInput)

    class Meta:
        model = Question
        fields = ["question_text", "question_type", "marks", "order"]
        widgets = {"question_text": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for i in range(1, MAX_OPTIONS + 1):
            self.fields[f"option_{i}"] = forms.CharField(required=False, max_length=300, label=f"Option {i}")
            self.fields[f"option_{i}"].widget.attrs["class"] = "form-control"
        if self.instance.pk and not self.is_bound:
            opts = list(self.instance.options.all())
            if self.instance.question_type == Question.Type.TRUE_FALSE:
                self.initial["correct"] = "true" if any(o.is_correct and o.option_text == "True" for o in opts) else "false"
            else:
                for i, o in enumerate(opts, start=1):
                    self.initial[f"option_{i}"] = o.option_text
                    if o.is_correct:
                        self.initial["correct"] = str(i)
        self.initial.setdefault("correct", "1")

    @property
    def option_fields(self):
        return [self[f"option_{i}"] for i in range(1, MAX_OPTIONS + 1)]

    def clean(self):
        data = super().clean()
        qtype, correct = data.get("question_type"), (data.get("correct") or "").strip().lower()
        if qtype == Question.Type.TRUE_FALSE:
            if correct not in {"true", "false"}:
                raise forms.ValidationError("Choose whether the correct answer is True or False.")
            data["parsed_options"] = [("True", correct == "true"), ("False", correct == "false")]
        elif qtype == Question.Type.MCQ:
            options = [(data.get(f"option_{i}", "").strip(), str(i)) for i in range(1, MAX_OPTIONS + 1)]
            options = [(text, idx) for text, idx in options if text]
            if len(options) < 2:
                raise forms.ValidationError("Provide at least two answer options.")
            if correct not in {idx for _, idx in options}:
                raise forms.ValidationError("Select which of the filled-in options is correct.")
            if len({t.lower() for t, _ in options}) != len(options):
                raise forms.ValidationError("Answer options must be different from each other.")
            data["parsed_options"] = [(text, idx == correct) for text, idx in options]
        return data

    @transaction.atomic
    def save_with_options(self, quiz):
        question = super().save(commit=False)
        question.quiz = quiz
        question.save()
        existing = list(question.options.all())
        AnswerOption.objects.filter(question=question).update(is_correct=False)  # avoid transient double-correct
        wanted = self.cleaned_data["parsed_options"]
        for i, (text, is_correct) in enumerate(wanted, start=1):
            if i <= len(existing):
                opt = existing[i - 1]
                opt.option_text, opt.is_correct, opt.order = text, is_correct, i
                opt.save()
            else:
                AnswerOption.objects.create(question=question, option_text=text, is_correct=is_correct, order=i)
        for extra in existing[len(wanted):]:
            extra.delete()
        return question
