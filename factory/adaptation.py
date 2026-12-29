"""Adaptation: the only thing that changes is *which* verified question comes next
(and a difficulty number). Question text/answers are never touched here — facts
stay under editor control.

Signals -> parameter changes
  player answers correctly      -> level += step_up
  player answers wrongly        -> level -= step_down
  player "too easy / too hard"  -> level +/- feedback_step
  editor "too easy / too hard"  -> that question's difficulty +/-1 (1..3)
Next question = unanswered *ready* question whose difficulty is closest to level.
"""
from .models import AdaptationEvent, AdaptationState, Answer, Question


def get_state():
    state, _ = AdaptationState.objects.get_or_create(pk=1)
    return state


def _log(signal, detail, param, before, after):
    AdaptationEvent.objects.create(signal=signal, detail=detail[:300], param=param,
                                   before=round(before, 2), after=round(after, 2))


def _clamp(state, value):
    return max(state.min_level, min(state.max_level, value))


def pick_next(attempt):
    """Return (question, target_level) or (None, level) when finished."""
    state = get_state()
    answered = attempt.answers.values_list("question_id", flat=True)
    if attempt.answers.count() >= attempt.max_questions:
        return None, state.level
    pool = list(attempt.quiz.questions.filter(status="ready").exclude(id__in=answered))
    if not pool:
        return None, state.level
    pool.sort(key=lambda q: (abs(q.difficulty - state.level), q.position, q.id))
    return pool[0], state.level


def record_answer(attempt, question, chosen):
    state = get_state()
    correct = chosen == question.correct_index
    before = state.level
    state.level = _clamp(state, before + (state.step_up if correct else -state.step_down))
    state.answers_seen += 1
    state.save()
    _log("answer_correct" if correct else "answer_wrong",
         f"Q#{question.id} (difficulty {question.difficulty})", "level", before, state.level)
    return Answer.objects.create(attempt=attempt, question=question, chosen=chosen, correct=correct,
                                 level_before=before, level_after=state.level)


def player_feedback(direction):
    state = get_state()
    before = state.level
    delta = state.feedback_step if direction == "easy" else -state.feedback_step
    state.level = _clamp(state, before + delta)
    state.save()
    _log("player_feedback", f"player said it was too {direction}", "level", before, state.level)


def editor_feedback(question, direction):
    before = question.difficulty
    after = max(1, min(3, before + (-1 if direction == "easy" else 1)))
    question.difficulty = after
    question.save(update_fields=["difficulty"])
    _log("editor_feedback", f"editor: Q#{question.id} is too {direction}", "question.difficulty", before, after)


def reset():
    """Back to initial parameters; event log cleared (and a reset event recorded)."""
    AdaptationEvent.objects.all().delete()
    AdaptationState.objects.all().delete()
    state = get_state()
    _log("reset", "all adaptation parameters restored to initial values", "level", state.level, state.level)
    return state


def next_preview():
    """For the Adaptation page: what would be served next at the current level."""
    state = get_state()
    qs = Question.objects.filter(status="ready")
    counts = {d: qs.filter(difficulty=d).count() for d in (1, 2, 3)}
    return {"level": state.level, "target": round(state.level), "counts": counts}
