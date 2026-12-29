"""JSON API used by the React interface (/app/). It reuses the same pipeline and
adaptation modules as the classic server-rendered pages, so both UIs behave identically."""
import json

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from . import adaptation, pipeline, sources
from .models import AdaptationEvent, Answer, Attempt, Question, Quiz, Topic


def spa(request):
    return ensure_csrf_cookie(lambda r: render(r, "factory/app.html"))(request)


def _body(request):
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return {}


def _topic_card(t, top):
    return {"id": t.pk, "title": t.title, "description": t.description, "image": t.image_url, "rank": t.rank,
            "views": t.views, "sample": t.is_sample, "pop": round(100 * (t.views or 0) / top),
            "materials": t.materials_status, "media": t.media_status, "generation": t.generation_status,
            "quizzes": t.quizzes.count()}


def _question(q, full=True):
    d = {"id": q.pk, "text": q.text, "image": q.image_url, "optionType": q.option_type, "options": q.options,
         "difficulty": q.difficulty, "status": q.status, "edited": q.edited}
    if full:
        d.update({"correct": q.correct_index, "explanation": q.explanation, "sourceUrl": q.source_url,
                  "sourceQuote": q.source_quote})
    return d


def _state(s):
    return {"level": round(s.level, 2), "stepUp": s.step_up, "stepDown": s.step_down, "feedbackStep": s.feedback_step,
            "min": s.min_level, "max": s.max_level, "seen": s.answers_seen}


def topics(request):
    ts = list(Topic.objects.all())
    top = max([t.views or 0 for t in ts] + [1])
    return JsonResponse({"topics": [_topic_card(t, top) for t in ts]})


@require_POST
def discover(request, mode):
    try:
        n = pipeline.discover_sample() if mode == "sample" else pipeline.discover_live()
        return JsonResponse({"ok": True, "message": f"{n} topics loaded."})
    except sources.SourceError as exc:
        return JsonResponse({"ok": False, "message": f"Could not fetch topics: {exc.message}"})


def topic_detail(request, pk):
    t = get_object_or_404(Topic, pk=pk)
    quizzes = []
    for qz in t.quizzes.all():
        quizzes.append({"id": qz.pk, "kind": qz.kind, "title": qz.title, "note": qz.note, "state": qz.state,
                        "questions": [_question(q) for q in qz.questions.all()]})
    return JsonResponse({"topic": {
        "id": t.pk, "title": t.title, "description": t.description, "image": t.image_url, "pageUrl": t.page_url,
        "rank": t.rank, "views": t.views, "sample": t.is_sample, "why": t.why_popular, "extract": t.extract,
        "media": t.media, "materials": t.materials_status, "mediaStatus": t.media_status,
        "generation": t.generation_status, "errors": t.errors}, "quizzes": quizzes})


@require_POST
def materials(request, pk):
    ok = pipeline.load_materials(get_object_or_404(Topic, pk=pk))
    return JsonResponse({"ok": bool(ok), "message": "Materials and media loaded." if ok else "Loading failed. See the stage status and retry."})


@require_POST
def media_retry(request, pk):
    t = get_object_or_404(Topic, pk=pk)
    ok = pipeline.load_media(t)
    if ok and t.quizzes.exists():
        pipeline.run_generation(t, kinds=["picture"])
    return JsonResponse({"ok": bool(ok), "message": "Media loaded." if ok else "Media is still failing."})


@require_POST
def generate(request, pk):
    ok = pipeline.run_generation(get_object_or_404(Topic, pk=pk))
    return JsonResponse({"ok": bool(ok), "message": "Five quizzes are ready for editing." if ok else "Generation failed. See the stage status."})


@require_POST
def quiz_ready(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    quiz.questions.update(status="ready")
    return JsonResponse({"ok": True, "message": f"{quiz.title} is ready to play."})


@require_POST
def question_update(request, pk):
    q = get_object_or_404(Question, pk=pk)
    b = _body(request)
    q.text = str(b.get("text", q.text)).strip() or q.text
    q.explanation = str(b.get("explanation", q.explanation)).strip()
    q.status = "ready" if b.get("status") == "ready" else "draft"
    opts = b.get("options")
    if q.option_type == "text" and isinstance(opts, list) and len(opts) == len(q.options) and all(str(o).strip() for o in opts):
        q.options = [str(o).strip() for o in opts]
    try:
        q.correct_index = max(0, min(len(q.options) - 1, int(b.get("correct", q.correct_index))))
    except (TypeError, ValueError):
        pass
    q.edited = True
    q.save()
    return JsonResponse({"ok": True, "message": "Question saved.", "question": _question(q)})


@require_POST
def question_difficulty(request, pk, direction):
    q = get_object_or_404(Question, pk=pk)
    adaptation.editor_feedback(q, "easy" if direction == "easy" else "hard")
    return JsonResponse({"ok": True, "message": f"Difficulty is now {q.difficulty}.", "question": _question(q)})


def play(request):
    quizzes = [{"id": qz.pk, "title": qz.title, "kind": qz.kind, "topic": qz.topic.title, "image": qz.topic.image_url,
                "ready": qz.ready_count} for qz in Quiz.objects.select_related("topic") if qz.ready_count]
    return JsonResponse({"quizzes": quizzes, "state": _state(adaptation.get_state())})


@require_POST
def play_start(request, pk):
    quiz = get_object_or_404(Quiz, pk=pk)
    ready = quiz.ready_count
    if not ready:
        return JsonResponse({"ok": False, "message": "This quiz has no ready questions."})
    att = Attempt.objects.create(quiz=quiz, max_questions=min(5, ready))
    return JsonResponse({"ok": True, "attempt": att.pk})


def attempt(request, pk):
    att = get_object_or_404(Attempt, pk=pk)
    state = adaptation.get_state()
    base = {"quiz": att.quiz.title, "quizId": att.quiz_id, "total": att.max_questions, "answered": att.answers.count(), "state": _state(state)}
    q, level = adaptation.pick_next(att)
    if q is None:
        att.finished = True
        att.save()
        answers = [{"id": a.pk, "text": a.question.text, "correct": a.correct, "sourceUrl": a.question.source_url}
                   for a in att.answers.select_related("question")]
        return JsonResponse({**base, "phase": "result", "score": att.answers.filter(correct=True).count(),
                             "count": len(answers), "answers": answers})
    return JsonResponse({**base, "phase": "question", "n": att.answers.count() + 1, "question": _question(q, full=False)})


@require_POST
def attempt_answer(request, pk):
    att = get_object_or_404(Attempt, pk=pk)
    b = _body(request)
    q = get_object_or_404(Question, pk=b.get("question"), quiz=att.quiz)
    if att.answers.filter(question=q).exists():
        return JsonResponse({"ok": False, "message": "Already answered."})
    try:
        chosen = int(b.get("choice"))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "message": "Pick an answer first."})
    ans = adaptation.record_answer(att, q, chosen)
    nxt, _ = adaptation.pick_next(att)
    st = adaptation.get_state()
    return JsonResponse({"ok": True, "correct": ans.correct, "correctIndex": q.correct_index, "chosen": chosen,
                         "explanation": q.explanation, "sourceUrl": q.source_url, "sourceQuote": q.source_quote,
                         "levelBefore": round(ans.level_before, 2), "levelAfter": round(ans.level_after, 2),
                         "hasNext": nxt is not None, "nextDifficulty": nxt.difficulty if nxt else None,
                         "state": _state(st)})


@require_POST
def attempt_feedback(request, pk, direction):
    adaptation.player_feedback("easy" if direction == "easy" else "hard")
    return JsonResponse({"ok": True, "state": _state(adaptation.get_state())})


def adaptation_info(request):
    ev = [{"id": e.pk, "time": e.created.strftime("%H:%M:%S"), "signal": e.signal, "detail": e.detail,
           "param": e.param, "before": e.before, "after": e.after} for e in AdaptationEvent.objects.all()[:30]]
    return JsonResponse({"state": _state(adaptation.get_state()), "events": ev, "preview": adaptation.next_preview()})


@require_POST
def adaptation_reset(request):
    adaptation.reset()
    return JsonResponse({"ok": True, "message": "Adaptation reset to initial values."})
