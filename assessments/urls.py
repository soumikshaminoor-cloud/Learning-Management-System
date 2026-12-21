from django.urls import path

from . import admin_views as adm, views

app_name = "assessments"

urlpatterns = [
    path("quiz/<slug:slug>/", views.quiz_instructions, name="instructions"),
    path("quiz/<slug:slug>/start/", views.quiz_start, name="start"),
    path("quiz/attempt/<int:pk>/", views.quiz_take, name="take"),
    path("quiz/attempt/<int:pk>/result/", views.quiz_result, name="result"),
    # administrator
    path("manage/quizzes/", adm.quiz_list, name="manage_list"),
    path("manage/courses/<int:course_pk>/quiz/", adm.quiz_edit, name="manage_edit"),
    path("manage/quizzes/<int:pk>/questions/", adm.question_list, name="manage_questions"),
    path("manage/quizzes/<int:pk>/publish/", adm.quiz_toggle_publish, name="manage_publish"),
    path("manage/quizzes/<int:quiz_pk>/questions/add/", adm.question_edit, name="question_add"),
    path("manage/questions/<int:pk>/edit/", adm.question_edit, name="question_edit"),
    path("manage/questions/<int:pk>/delete/", adm.question_delete, name="question_delete"),
    path("manage/quiz-results/", adm.results_list, name="manage_results"),
    path("manage/quiz-results/<int:pk>/", adm.attempt_detail, name="manage_attempt"),
]
