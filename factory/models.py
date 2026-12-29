"""Data model.

Pipeline states live on Topic (one field per stage) so the editor can always see
*which* stage failed. Quiz/Question carry the editing + readiness state.
Adaptation state is a single row (AdaptationState) plus an event log
(AdaptationEvent) so every change the system makes to itself is visible.
"""
from django.db import models


class Topic(models.Model):
    STAGE_CHOICES = [("pending", "Pending"), ("ok", "OK"), ("failed", "Failed")]

    wiki_title = models.CharField(max_length=200, unique=True)
    title = models.CharField(max_length=200)
    description = models.CharField(max_length=300, blank=True)
    summary = models.TextField(blank=True)
    extract = models.TextField(blank=True, help_text="Source text used by the generator")
    image_url = models.CharField(max_length=500, blank=True)
    page_url = models.CharField(max_length=500, blank=True)
    media = models.JSONField(default=list, blank=True)  # [{url, caption}]
    origin = models.CharField(max_length=20, default="wikipedia")  # wikipedia | sample
    rank = models.IntegerField(null=True, blank=True)
    views = models.IntegerField(null=True, blank=True)
    views_date = models.DateField(null=True, blank=True)
    why_popular = models.TextField(blank=True)

    materials_status = models.CharField(max_length=10, choices=STAGE_CHOICES, default="pending")
    media_status = models.CharField(max_length=10, choices=STAGE_CHOICES, default="pending")
    generation_status = models.CharField(max_length=10, choices=STAGE_CHOICES, default="pending")
    errors = models.JSONField(default=dict, blank=True)  # {"materials": "msg", ...}
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["rank", "title"]

    def __str__(self):
        return self.title

    @property
    def is_sample(self):
        return self.origin == "sample"


class Quiz(models.Model):
    KINDS = [
        ("cloze", "Fill the blank"),
        ("numbers", "Numbers & dates"),
        ("truefalse", "True or false"),
        ("picture", "Guess by picture"),
        ("clue", "Name the topic"),
    ]
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="quizzes")
    kind = models.CharField(max_length=20, choices=KINDS)
    title = models.CharField(max_length=200)
    note = models.CharField(max_length=300, blank=True)  # e.g. why it is empty
    position = models.IntegerField(default=0)

    class Meta:
        ordering = ["position"]

    def __str__(self):
        return self.title

    @property
    def ready_count(self):
        return self.questions.filter(status="ready").count()

    @property
    def state(self):
        total = self.questions.count()
        if total == 0:
            return "empty"
        ready = self.ready_count
        return "ready" if ready == total else ("partial" if ready else "draft")


class Question(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    image_url = models.CharField(max_length=500, blank=True)
    option_type = models.CharField(max_length=10, default="text")  # text | image
    options = models.JSONField(default=list)
    correct_index = models.IntegerField(default=0)
    explanation = models.TextField(blank=True)
    source_url = models.CharField(max_length=500, blank=True)
    source_quote = models.TextField(blank=True)
    difficulty = models.IntegerField(default=2)  # 1 easy .. 3 hard
    status = models.CharField(max_length=10, default="draft")  # draft | ready
    edited = models.BooleanField(default=False)  # touched by a human editor
    position = models.IntegerField(default=0)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "id"]

    @property
    def correct_text(self):
        return self.options[self.correct_index]


class Attempt(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    started = models.DateTimeField(auto_now_add=True)
    finished = models.BooleanField(default=False)
    max_questions = models.IntegerField(default=5)


class Answer(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    chosen = models.IntegerField()
    correct = models.BooleanField()
    level_before = models.FloatField()
    level_after = models.FloatField()
    created = models.DateTimeField(auto_now_add=True)


class AdaptationState(models.Model):
    """Single row (pk=1). Initial values here are the 'initial parameters' in the README."""

    level = models.FloatField(default=2.0)       # player level, 1.0 .. 3.0
    step_up = models.FloatField(default=0.3)     # added after a correct answer
    step_down = models.FloatField(default=0.5)   # subtracted after a wrong answer
    feedback_step = models.FloatField(default=0.5)  # "too easy / too hard" button
    min_level = models.FloatField(default=1.0)
    max_level = models.FloatField(default=3.0)
    answers_seen = models.IntegerField(default=0)
    updated = models.DateTimeField(auto_now=True)


class AdaptationEvent(models.Model):
    created = models.DateTimeField(auto_now_add=True)
    signal = models.CharField(max_length=40)   # answer_correct, answer_wrong, player_feedback, editor_feedback, reset
    detail = models.CharField(max_length=300)
    param = models.CharField(max_length=40)
    before = models.FloatField()
    after = models.FloatField()

    class Meta:
        ordering = ["-id"]
