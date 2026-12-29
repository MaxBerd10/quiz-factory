from django.urls import path

from . import api

urlpatterns = [
    path("", api.spa, name="app"),
    path("api/topics/", api.topics),
    path("api/topics/discover/<str:mode>/", api.discover),
    path("api/topics/<int:pk>/", api.topic_detail),
    path("api/topics/<int:pk>/materials/", api.materials),
    path("api/topics/<int:pk>/media/", api.media_retry),
    path("api/topics/<int:pk>/generate/", api.generate),
    path("api/quizzes/<int:pk>/ready/", api.quiz_ready),
    path("api/questions/<int:pk>/", api.question_update),
    path("api/questions/<int:pk>/difficulty/<str:direction>/", api.question_difficulty),
    path("api/play/", api.play),
    path("api/play/<int:pk>/start/", api.play_start),
    path("api/attempt/<int:pk>/", api.attempt),
    path("api/attempt/<int:pk>/answer/", api.attempt_answer),
    path("api/attempt/<int:pk>/feedback/<str:direction>/", api.attempt_feedback),
    path("api/adaptation/", api.adaptation_info),
    path("api/adaptation/reset/", api.adaptation_reset),
]
