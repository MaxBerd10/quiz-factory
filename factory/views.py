from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import adaptation, pipeline, sources
from .models import AdaptationEvent, Answer, Attempt, Question, Quiz, Topic


# ---------------------------------------------------------------- editor
def topics(request):
    ts = list(Topic.objects.all())
    top = max([t.views or 0 for t in ts] + [1])
    for t in ts:
        t.pop = round(100 * (t.views or 0) / top)  # popularity bar, relative to the most-viewed topic shown
    return render(request, "factory/topics.html", {"topics": ts, "failed": request.session.pop("discover_failed", False)})


@require_POST
def discover(request, mode):
    try:
        n = pipeline.discover_sample() if mode == "sample" else pipeline.discover_live()
        messages.success(request, f"{n} topics loaded ({'sample data' if mode == 'sample' else 'Wikipedia most-viewed'}).")
    except sources.SourceError as exc:
        messages.error(request, f"Could not fetch topics: {exc.message}")
        request.session["discover_failed"] = True
    return redirect("topics")


def topic_detail(request, pk):
    topic = get_object_or_404(Topic, pk=pk)
    return render(request, "factory/topic.html", {"topic": topic, "quizzes": topic.quizzes.all()})


@require_POST
def materials(request, pk):
    topic = get_object_or_404(Topic, pk=pk)
    if pipeline.load_materials(topic):
        messages.success(request, "Materials and media loaded.")
    else:
        messages.error(request, "Loading failed — see the stage status below and press Retry.")
    return redirect("topic", pk=pk)


@require_POST
def media_retry(request, pk):
    topic = get_object_or_404(Topic, pk=pk)
    if pipeline.load_media(topic):
        pipeline.run_generation(topic, kinds=["picture"]) if topic.quizzes.exists() else None
        messages.success(request, "Media loaded.")
    else:
        messages.error(request, "Media still failing — see below.")
    return redirect("topic", pk=pk)


@require_POST
def generate(request, pk):
    topic = get_object_or_404(Topic, pk=pk)
    if pipeline.run_generation(topic):
        messages.success(request, "Five quizzes are ready for editing (questions start as drafts).")
    else:
        messages.error(request, "Generation failed — see the stage status below.")
    return redirect("topic", pk=pk)


@require_POST
def quiz_ready(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    quiz.questions.update(status="ready")
    messages.success(request, f"“{quiz.title}” marked ready to publish.")
    return redirect("topic", pk=quiz.topic_id)


def question_edit(request, pk):
    q = get_object_or_404(Question, pk=pk)
    if request.method == "POST":
        q.text = request.POST.get("text", q.text).strip()
        q.explanation = request.POST.get("explanation", "").strip()
        q.status = "ready" if request.POST.get("status") == "ready" else "draft"
        opts = [request.POST.get(f"opt{i}", "").strip() for i in range(len(q.options))]
        if all(opts):
            q.options = opts
        try:
            q.correct_index = max(0, min(len(q.options) - 1, int(request.POST.get("correct", q.correct_index))))
        except ValueError:
            pass
        q.edited = True
        q.save()
        messages.success(request, "Question saved. It will appear like this in the next attempt.")
        return redirect("topic", pk=q.quiz.topic_id)
    return render(request, "factory/question_edit.html", {"q": q, "opts": list(enumerate(q.options))})


@require_POST
def question_difficulty(request, pk, direction):
    q = get_object_or_404(Question, pk=pk)
    adaptation.editor_feedback(q, "easy" if direction == "easy" else "hard")
    messages.success(request, f"Difficulty of this question is now {q.difficulty}.")
    return redirect("topic", pk=q.quiz.topic_id)


# ---------------------------------------------------------------- player
def play_list(request):
    quizzes = [qz for qz in Quiz.objects.select_related("topic") if qz.ready_count]
    return render(request, "factory/play_list.html", {"quizzes": quizzes, "state": adaptation.get_state()})


@require_POST
def play_start(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    ready = quiz.ready_count
    if not ready:
        messages.error(request, "This quiz has no ready questions yet.")
        return redirect("play")
    attempt = Attempt.objects.create(quiz=quiz, max_questions=min(5, ready))
    return redirect("attempt", pk=attempt.pk)


def attempt_view(request, pk):
    attempt = get_object_or_404(Attempt, pk=pk)
    fb_id = request.GET.get("fb")
    if fb_id:
        ans = get_object_or_404(Answer, pk=fb_id, attempt=attempt)
        nxt, target = adaptation.pick_next(attempt)
        return render(request, "factory/attempt_feedback.html",
                      {"attempt": attempt, "ans": ans, "q": ans.question, "has_next": nxt is not None,
                       "state": adaptation.get_state(), "next_q": nxt})
    q, level = adaptation.pick_next(attempt)
    if q is None:
        attempt.finished = True
        attempt.save()
        score = attempt.answers.filter(correct=True).count()
        return render(request, "factory/attempt_result.html",
                      {"attempt": attempt, "score": score, "total": attempt.answers.count(),
                       "answers": attempt.answers.select_related("question"), "state": adaptation.get_state()})
    return render(request, "factory/attempt_question.html",
                  {"attempt": attempt, "q": q, "level": level, "n": attempt.answers.count() + 1,
                   "options": list(enumerate(q.options))})


@require_POST
def attempt_answer(request, pk):
    attempt = get_object_or_404(Attempt, pk=pk)
    q = get_object_or_404(Question, pk=request.POST.get("question"), quiz=attempt.quiz)
    if attempt.answers.filter(question=q).exists():
        return redirect("attempt", pk=pk)
    try:
        chosen = int(request.POST.get("choice"))
    except (TypeError, ValueError):
        messages.error(request, "Pick an answer first.")
        return redirect("attempt", pk=pk)
    ans = adaptation.record_answer(attempt, q, chosen)
    return redirect(f"{reverse('attempt', args=[pk])}?fb={ans.pk}")


@require_POST
def attempt_feedback(request, pk, direction):
    adaptation.player_feedback("easy" if direction == "easy" else "hard")
    messages.success(request, f"Thanks — noted that it felt too {direction}. Level is now {adaptation.get_state().level:.1f}.")
    return redirect("attempt", pk=pk)


# ---------------------------------------------------------------- adaptation
def adaptation_view(request):
    return render(request, "factory/adaptation.html",
                  {"state": adaptation.get_state(), "events": AdaptationEvent.objects.all()[:30],
                   "preview": adaptation.next_preview()})


@require_POST
def adaptation_reset(request):
    adaptation.reset()
    messages.success(request, "Adaptation reset to initial values.")
    return redirect("adaptation")
