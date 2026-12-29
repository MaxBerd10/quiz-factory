from django.urls import path

from . import api, views as v

urlpatterns = [
    path("", v.topics, name="topics"),
    path("topics/discover/<str:mode>/", v.discover, name="discover"),
    path("topics/<int:pk>/", v.topic_detail, name="topic"),
    path("topics/<int:pk>/materials/", v.materials, name="materials"),
    path("topics/<int:pk>/media/", v.media_retry, name="media_retry"),
    path("topics/<int:pk>/generate/", v.generate, name="generate"),
    path("quizzes/<int:pk>/ready/", v.quiz_ready, name="quiz_ready"),
    path("questions/<int:pk>/edit/", v.question_edit, name="question_edit"),
    path("questions/<int:pk>/difficulty/<str:direction>/", v.question_difficulty, name="question_difficulty"),
    path("play/", v.play_list, name="play"),
    path("play/<int:pk>/start/", v.play_start, name="play_start"),
    path("attempt/<int:pk>/", v.attempt_view, name="attempt"),
    path("attempt/<int:pk>/answer/", v.attempt_answer, name="attempt_answer"),
    path("attempt/<int:pk>/feedback/<str:direction>/", v.attempt_feedback, name="attempt_feedback"),
    path("adaptation/", v.adaptation_view, name="adaptation"),
    path("adaptation/reset/", v.adaptation_reset, name="adaptation_reset"),
]
