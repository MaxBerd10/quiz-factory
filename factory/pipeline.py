"""Pipeline stages with explicit state: materials -> media -> generation.
A failure is stored on the topic (stage status + message) and never raised to the user as a 500."""
from . import generator, llm, sources
from .models import Topic
from .sample_data import IMG, SAMPLE_DATE, SAMPLE_TOPICS


def _fail(topic, stage, message):
    setattr(topic, f"{stage}_status", "failed")
    topic.errors = {**topic.errors, stage: message}
    topic.save()


def _ok(topic, stage):
    setattr(topic, f"{stage}_status", "ok")
    topic.errors = {k: v for k, v in topic.errors.items() if k != stage}
    topic.save()


def discover_live():
    """Fetch most-viewed articles -> Topic rows. Raises SourceError for the view to display."""
    items = sources.fetch_trending()
    for it in items:
        Topic.objects.update_or_create(
            wiki_title=it["wiki_title"], defaults={"title": it["title"], "rank": it["rank"],
                                                    "views": it["views"], "views_date": it["date"]})
    return len(items)


def discover_sample():
    for t in SAMPLE_TOPICS:
        topic, _ = Topic.objects.get_or_create(wiki_title=t["wiki_title"], defaults={"title": t["title"]})
        topic.title, topic.origin, topic.rank, topic.views, topic.views_date = t["title"], "sample", t["rank"], t["views"], SAMPLE_DATE
        topic.description, topic.extract, topic.summary = t["description"], t["extract"], t["extract"].split(". ")[0] + "."
        topic.image_url = IMG.format(t["img"])
        topic.page_url = f"https://en.wikipedia.org/wiki/{t['wiki_title']}"
        topic.media = []
        topic.why_popular = ("SAMPLE DATA: rank and view numbers are illustrative placeholders. "
                             "Run “Fetch trending from Wikipedia” to get real figures. "
                             f"Article: {topic.page_url}")
        topic.materials_status = topic.media_status = "ok"
        topic.save()
    return len(SAMPLE_TOPICS)


def load_materials(topic):
    if topic.is_sample:
        return True
    try:
        m = sources.fetch_materials(topic.wiki_title)
    except sources.SourceError as exc:
        _fail(topic, "materials", exc.message)
        return False
    topic.title, topic.description, topic.summary = m["title"], m["description"], m["summary"]
    topic.extract, topic.image_url, topic.page_url = m["extract"], m["image_url"], m["page_url"]
    topic.why_popular = sources.why_popular_text(topic.rank, topic.views, topic.views_date, topic.description, topic.page_url)
    ai = llm.why_popular(topic.title, topic.extract, topic.rank, topic.views) if llm.enabled() else None
    if ai:
        topic.why_popular += f"\n\nAI-written note (based only on the article text): {ai}"
    _ok(topic, "materials")
    return load_media(topic)


def load_media(topic):
    if topic.is_sample:
        return True
    try:
        topic.media = sources.fetch_media(topic.wiki_title, topic.image_url)
    except sources.SourceError as exc:
        _fail(topic, "media", exc.message)
        return False
    _ok(topic, "media")
    return True


def run_generation(topic, kinds=None):
    if topic.materials_status != "ok":
        _fail(topic, "generation", "Materials are not loaded yet.")
        return False
    try:
        generator.generate_quizzes(topic, kinds)
    except Exception as exc:  # generator bugs must show up as a stage error, not a crash
        _fail(topic, "generation", f"{type(exc).__name__}: {exc}")
        return False
    _ok(topic, "generation")
    return True
