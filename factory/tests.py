"""Offline tests. Wikipedia can't be reached from every machine, so the HTTP layer
(`sources.http_json`, `sources.url_ok`) is replaced by recorded-shape fixtures."""
import datetime as dt
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from . import adaptation, generator, pipeline, sources
from .models import AdaptationState, Question, Quiz, Topic

TOP = {"items": [{"articles": [
    {"article": "Main_Page", "views": 9, "rank": 1}, {"article": "Special:Search", "views": 8, "rank": 2},
    {"article": "Moon", "views": 5000, "rank": 3}, {"article": "Tokyo", "views": 4000, "rank": 4}]}]}
SUMMARY = {"title": "Moon", "description": "Natural satellite", "extract": "The Moon is Earth's only natural satellite.",
           "thumbnail": {"source": "https://upload.example/moon.jpg"},
           "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Moon"}}}
API = {"query": {"pages": {"1": {"extract": next(t for t in __import__("factory.sample_data", fromlist=["x"]).SAMPLE_TOPICS if t["title"] == "Moon")["extract"]}}}}
MEDIA = {"items": [{"type": "image", "showInGallery": True, "caption": {"text": "The full Moon seen from Earth at night."},
                    "original": {"source": "https://upload.example/full.jpg"}}]}


def fake_http(url, params=None, **kw):
    if "pageviews" in url:
        return TOP
    if "page/summary" in url:
        return SUMMARY
    if "media-list" in url:
        return MEDIA
    return API


class SourcesTests(TestCase):
    def test_trending_filters_non_articles(self):
        with mock.patch.object(sources, "http_json", fake_http):
            items = sources.fetch_trending(today=dt.date(2026, 12, 21))
        self.assertEqual([i["title"] for i in items], ["Moon", "Tokyo"])
        self.assertEqual(items[0]["rank"], 3)

    def test_trending_error_is_source_error(self):
        def boom(*a, **k):
            raise sources.SourceError("materials", "down")
        with mock.patch.object(sources, "http_json", boom), self.assertRaises(sources.SourceError):
            sources.fetch_trending(today=dt.date(2026, 12, 21))

    def test_materials_and_media(self):
        with mock.patch.object(sources, "http_json", fake_http), mock.patch.object(sources, "url_ok", lambda u: True):
            m = sources.fetch_materials("Moon")
            media = sources.fetch_media("Moon", m["image_url"])
        self.assertIn("384,400", m["extract"])
        self.assertEqual(media[0]["caption"], "The full Moon seen from Earth at night.")

    def test_media_unreachable_image_fails_stage(self):
        with mock.patch.object(sources, "http_json", fake_http), mock.patch.object(sources, "url_ok", lambda u: False):
            with self.assertRaises(sources.SourceError) as cm:
                sources.fetch_media("Moon", "https://upload.example/moon.jpg")
        self.assertEqual(cm.exception.stage, "media")


class PipelineTests(TestCase):
    def test_failed_stage_is_visible_and_retry_recovers(self):
        t = Topic.objects.create(wiki_title="Moon", title="Moon", rank=3, views=5)
        def boom(*a, **k):
            raise sources.SourceError("materials", "network down")
        with mock.patch.object(sources, "http_json", boom):
            self.assertFalse(pipeline.load_materials(t))
        t.refresh_from_db()
        self.assertEqual(t.materials_status, "failed")
        self.assertIn("network down", t.errors["materials"])
        page = self.client.get(reverse("topic", args=[t.pk])).content.decode()
        self.assertIn("Stage “materials” failed", page)
        self.assertIn("Retry materials", page)
        with mock.patch.object(sources, "http_json", fake_http), mock.patch.object(sources, "url_ok", lambda u: True):
            self.assertTrue(pipeline.load_materials(t))
        t.refresh_from_db()
        self.assertEqual((t.materials_status, t.media_status, t.errors), ("ok", "ok", {}))

    def test_media_failure_does_not_block_text_quizzes(self):
        pipeline.discover_sample()
        t = Topic.objects.get(title="Moon")
        t.media_status = "failed"; t.errors = {"media": "x"}; t.save()
        pipeline.run_generation(t)
        self.assertEqual(t.quizzes.count(), 5)
        pic = t.quizzes.get(kind="picture")
        self.assertEqual(pic.questions.count(), 0)
        self.assertIn("Media failed", pic.note)
        self.assertGreater(t.quizzes.get(kind="cloze").questions.count(), 0)

    def test_generation_without_materials_fails_cleanly(self):
        t = Topic.objects.create(wiki_title="X", title="X")
        self.assertFalse(pipeline.run_generation(t))
        t.refresh_from_db()
        self.assertEqual(t.generation_status, "failed")


class GeneratorTests(TestCase):
    def setUp(self):
        pipeline.discover_sample()

    def test_five_quizzes_each_with_sourced_questions(self):
        for t in Topic.objects.all():
            pipeline.run_generation(t)
            kinds = set(t.quizzes.values_list("kind", flat=True))
            self.assertEqual(kinds, {"cloze", "numbers", "truefalse", "picture", "clue"}, t.title)
            for qz in t.quizzes.all():
                self.assertGreater(qz.questions.count(), 0, f"{t.title}/{qz.kind} empty")
                for q in qz.questions.all():
                    self.assertTrue(q.source_url.startswith("https://en.wikipedia.org/wiki/"))
                    self.assertTrue(q.source_quote)
                    self.assertTrue(0 <= q.correct_index < len(q.options))
                    self.assertEqual(len(set(q.options)), len(q.options), f"duplicate options: {q.text}")
                    self.assertIn(q.difficulty, (1, 2, 3))

    def test_mechanics_include_text_image_and_truefalse(self):
        t = Topic.objects.get(title="Tokyo"); pipeline.run_generation(t)
        qs = Question.objects.filter(quiz__topic=t)
        self.assertTrue(qs.filter(image_url__gt="").exists())
        self.assertTrue(qs.filter(option_type="image").exists())
        self.assertTrue(qs.filter(options=["True", "False"]).exists())

    def test_numbers_answer_is_the_source_number(self):
        t = Topic.objects.get(title="Moon"); pipeline.run_generation(t)
        q = t.quizzes.get(kind="numbers").questions.first()
        self.assertIn(q.correct_text, q.source_quote)

    def test_false_statement_differs_from_source(self):
        t = Topic.objects.get(title="Moon"); pipeline.run_generation(t)
        for q in t.quizzes.get(kind="truefalse").questions.all():
            if q.correct_text == "False":
                self.assertNotEqual(q.text, q.source_quote)
            else:
                self.assertEqual(q.text, q.source_quote)

    def test_regeneration_keeps_edited_quizzes(self):
        t = Topic.objects.get(title="Moon"); pipeline.run_generation(t)
        q = t.quizzes.get(kind="cloze").questions.first()
        q.text = "EDITED"; q.edited = True; q.save()
        pipeline.run_generation(t)
        self.assertTrue(Question.objects.filter(pk=q.pk, text="EDITED").exists())


class FullScenarioTests(TestCase):
    """The task's verification scenario, end to end."""

    def setUp(self):
        pipeline.discover_sample()
        self.topic = Topic.objects.get(title="Moon")

    def _ready_quiz(self):
        self.client.post(reverse("generate", args=[self.topic.pk]))
        quiz = self.topic.quizzes.get(kind="cloze")
        self.client.post(reverse("quiz_ready", args=[quiz.pk]))
        return quiz

    def test_choose_topic_generate_five_play_edit_persist(self):
        self.assertEqual(self.client.get(reverse("topics")).status_code, 200)
        quiz = self._ready_quiz()
        self.assertEqual(self.topic.quizzes.count(), 5)
        self.assertIn(quiz.title, self.client.get(reverse("play")).content.decode())
        # play one
        r = self.client.post(reverse("play_start", args=[quiz.pk]), follow=True)
        self.assertContains(r, "question 1")
        # edit a question, ready state persisted, visible in next attempt
        q = quiz.questions.first()
        self.client.post(reverse("question_edit", args=[q.pk]), {
            "text": "EDITED QUESTION TEXT", "opt0": "a", "opt1": "b", "opt2": "c", "opt3": "d",
            "correct": "2", "explanation": "because", "status": "ready"})
        q.refresh_from_db()
        self.assertEqual((q.text, q.correct_index, q.status, q.edited), ("EDITED QUESTION TEXT", 2, "ready", True))
        # make the edited one the only candidate -> it must be served
        quiz.questions.exclude(pk=q.pk).update(status="draft")
        r = self.client.post(reverse("play_start", args=[quiz.pk]), follow=True)
        self.assertContains(r, "EDITED QUESTION TEXT")

    def test_draft_questions_are_not_playable(self):
        self.client.post(reverse("generate", args=[self.topic.pk]))
        quiz = self.topic.quizzes.get(kind="cloze")
        r = self.client.post(reverse("play_start", args=[quiz.pk]), follow=True)
        self.assertContains(r, "no ready questions")

    def test_adaptation_changes_level_and_next_difficulty(self):
        quiz = self._ready_quiz()
        quiz.questions.update(status="draft")
        for d, i in ((1, 0), (2, 1), (3, 2)):
            Question.objects.filter(pk=quiz.questions.all()[i].pk).update(difficulty=d, status="ready")
        att = self.client.post(reverse("play_start", args=[quiz.pk]), follow=True).context["attempt"]
        q, _ = adaptation.pick_next(att)
        self.assertEqual(q.difficulty, 2)                       # level 2.0 -> medium first
        adaptation.record_answer(att, q, q.correct_index)       # correct -> 2.3
        self.assertAlmostEqual(adaptation.get_state().level, 2.3)
        q2, _ = adaptation.pick_next(att)
        self.assertEqual(q2.difficulty, 3)                      # harder next
        adaptation.record_answer(att, q2, (q2.correct_index + 1) % 4)  # wrong -> 1.8
        self.assertAlmostEqual(adaptation.get_state().level, 1.8)
        q3, _ = adaptation.pick_next(att)
        self.assertEqual(q3.difficulty, 1)                      # easier again
        text_before = Question.objects.get(pk=q3.pk).text
        self.assertEqual(text_before, q3.text)                  # facts untouched

    def test_level_is_clamped_and_reset_restores_defaults(self):
        for _ in range(10):
            adaptation.player_feedback("hard")
        self.assertEqual(adaptation.get_state().level, 1.0)
        self.assertGreater(self.client.get(reverse("adaptation")).content.decode().count("player_feedback"), 0)
        self.client.post(reverse("adaptation_reset"))
        s = AdaptationState.objects.get(pk=1)
        self.assertEqual(s.level, 2.0)

    def test_editor_difficulty_feedback_logged(self):
        quiz = self._ready_quiz()
        q = quiz.questions.first(); q.difficulty = 2; q.save()
        self.client.post(reverse("question_difficulty", args=[q.pk, "hard"]))
        q.refresh_from_db()
        self.assertEqual(q.difficulty, 3)   # editor: "too hard" -> label it harder
        self.client.post(reverse("question_difficulty", args=[q.pk, "easy"]))
        q.refresh_from_db()
        self.assertEqual(q.difficulty, 2)
        from .models import AdaptationEvent
        self.assertEqual(AdaptationEvent.objects.filter(signal="editor_feedback").count(), 2)

    def test_empty_states(self):
        Topic.objects.all().delete()
        self.assertContains(self.client.get(reverse("topics")), "No topics yet")
        self.assertContains(self.client.get(reverse("play")), "Nothing to play yet")
        self.assertContains(self.client.get(reverse("adaptation")), "No changes yet")


class LLMTests(TestCase):
    def setUp(self):
        pipeline.discover_sample()
        self.topic = Topic.objects.get(title="Moon")

    def _gen(self, fake):
        from unittest import mock
        from . import llm
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "test-not-a-real-key"}), \
                mock.patch.object(llm, "_call", fake):
            pipeline.run_generation(self.topic)

    def test_off_without_key(self):
        from . import llm
        import os
        os.environ.pop("GEMINI_API_KEY", None)
        self.assertFalse(llm.enabled())
        pipeline.run_generation(self.topic)
        self.assertFalse(Question.objects.filter(explanation__contains="by AI").exists())

    def test_reworded_question_is_used_answer_unchanged(self):
        before = None
        self._gen(lambda prompt, **k: {"question": "Which body does the Moon orbit?"})
        q = self.topic.quizzes.get(kind="cloze").questions.first()
        self.assertEqual(q.text, "Which body does the Moon orbit?")
        self.assertIn(q.correct_text, q.source_quote)   # answer still comes from the source sentence

    def test_answer_leak_or_failure_falls_back_to_rules(self):
        self._gen(lambda prompt, **k: None)             # network/key failure
        q = self.topic.quizzes.get(kind="cloze").questions.first()
        self.assertIn("_____", q.text)
        Quiz.objects.all().delete()
        self._gen(lambda prompt, **k: {"question": "The answer is Earth, right?"} if "Earth" in prompt else {"question": "ok?"})
        for q in self.topic.quizzes.get(kind="cloze").questions.all():
            self.assertNotIn(q.correct_text.lower(), q.text.lower())


class SentenceSplitRegression(TestCase):
    def test_abbreviations_do_not_split_sentences(self):
        from .generator import sentences
        text = ("Harry Potter is a fantasy series developed by Francesca Gardiner for HBO, "
                "based on the book series by J. K. Rowling. It follows the film series "
                "distributed by Warner Bros. Pictures, and is part of the Wizarding World franchise.")
        out = sentences(text)
        self.assertEqual(len(out), 2)
        self.assertTrue(out[0].endswith("J. K. Rowling."))
        self.assertIn("Warner Bros. Pictures", out[1])

    def test_year_distractors_stay_plausible(self):
        import random
        from .generator import numeric_distractors
        for lvl in (1, 2, 3):
            for d in numeric_distractors("2024", lvl, random.Random(lvl)):
                self.assertTrue(1000 <= int(d) <= 2100)


class ReactApiTests(TestCase):
    """The React interface talks to /api/*; it must use the same pipeline and adaptation as the classic pages."""

    def setUp(self):
        from . import pipeline
        pipeline.discover_sample()
        self.topic = Topic.objects.first()

    def test_spa_page_and_topic_list(self):
        self.assertContains(self.client.get("/app/"), 'id="root"')
        data = self.client.get("/api/topics/").json()
        self.assertEqual(len(data["topics"]), 6)

    def test_full_round_through_api(self):
        import json
        j = lambda r: r.json()
        post = lambda url, body=None: self.client.post(url, json.dumps(body or {}), content_type="application/json")
        self.assertTrue(j(post(f"/api/topics/{self.topic.pk}/materials/"))["ok"])
        self.assertTrue(j(post(f"/api/topics/{self.topic.pk}/generate/"))["ok"])
        detail = j(self.client.get(f"/api/topics/{self.topic.pk}/"))
        self.assertEqual(len(detail["quizzes"]), 5)
        quiz = detail["quizzes"][0]
        post(f"/api/quizzes/{quiz['id']}/ready/")
        att = j(post(f"/api/play/{quiz['id']}/start/"))["attempt"]
        cur = j(self.client.get(f"/api/attempt/{att}/"))
        self.assertEqual(cur["phase"], "question")
        self.assertNotIn("correct", cur["question"])  # the answer is not sent to the player before answering
        r = j(post(f"/api/attempt/{att}/answer/", {"question": cur["question"]["id"], "choice": 0}))
        self.assertTrue(r["ok"])
        self.assertNotEqual(r["levelBefore"], r["levelAfter"])
        self.assertEqual(j(self.client.get("/api/adaptation/"))["events"][0]["signal"].startswith("answer"), True)
        q = quiz["questions"][0]
        out = j(post(f"/api/questions/{q['id']}/", {"text": "Edited via API?", "status": "ready"}))
        self.assertTrue(out["question"]["edited"])


class DistractorTypeTests(TestCase):
    def test_types_and_filters(self):
        from .generator import etype, same_type
        self.assertEqual(etype("January"), "month")
        self.assertEqual(etype("Yucatán Peninsula"), "place")
        self.assertEqual(etype("Warner Bros"), "org")
        self.assertEqual(etype("Francesca Gardiner"), "person")
        pool = ["January", "Mark Mylod", "Nick Frost", "John Lithgow", "Cuba Libre", "Paapa Essiedu"]
        out = same_type("Francesca Gardiner", pool, "Developed by Francesca Gardiner for HBO.")
        self.assertNotIn("January", out)
        self.assertTrue(all(etype(e) == "person" for e in out[:3]))

    def test_place_blank_gets_no_month(self):
        from .generator import same_type
        out = same_type("Yucatán Peninsula", ["January", "Caribbean", "Gulf Coast", "Council of State"], "x")
        self.assertNotIn("January", out)
