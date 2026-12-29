"""Rule-based quiz generator (no API key, deterministic).

Five quizzes per topic, four different mechanics:
  cloze      text MCQ       blank out a named entity from a source sentence
  numbers    text MCQ       blank out a number/year; distractors scaled by difficulty
  truefalse  true/false     real sentence, or the same sentence with its number altered
  picture    image MCQ      picture -> topic title, and title -> pick the picture (+ captions)
  clue       text MCQ       source sentence with the title masked -> which topic?

Every question stores the source sentence and the article URL (question -> source link).
Difficulty is a rule, not a guess: closer distractors = harder.
"""
import random
import re

from . import llm
from .models import Question, Quiz
from .sample_data import SAMPLE_POOL_IMAGES

QUIZ_POOL = 6
GENERIC_ENTITIES = ["Paris", "Isaac Newton", "Pacific Ocean", "Roman Empire", "Albert Einstein",
                    "Amazon River", "Mount Fuji", "Leonardo da Vinci", "Sahara", "Berlin"]
GENERIC_TITLES = ["Eiffel Tower", "Photosynthesis", "Roman Empire", "Jazz", "Great Barrier Reef", "Volcano"]
MONTHS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"}
PLACE_WORDS = {"Peninsula", "Sea", "Ocean", "Island", "Islands", "River", "Mountain", "Mountains", "Gulf", "Bay", "City",
               "Republic", "States", "Kingdom", "Strait", "Lake", "Cape", "Desert", "Valley", "Empire", "Coast", "Canal"}
ORG_WORDS = {"Inc", "Co", "Corp", "Bros", "Films", "Film", "Television", "Entertainment", "Council", "Party", "Union",
             "University", "Company", "Bank", "Studios", "Pictures", "Organization", "Committee", "Ministry", "Army",
             "Government", "Assembly", "Congress", "League", "Association"}
GENERIC_BY_TYPE = {
    "place": ["Pacific Ocean", "Amazon River", "Mount Fuji", "Iberian Peninsula", "Baltic Sea", "Sahara Desert"],
    "person": ["Isaac Newton", "Albert Einstein", "Leonardo da Vinci", "Marie Curie", "Nelson Mandela"],
    "org": ["World Bank", "United Nations", "Royal Society", "Red Cross", "European Union"],
    "other": ["Paris", "Berlin", "Sahara", "Atlantic", "Renaissance", "Industrial Revolution"],
}
NUM_RE = re.compile(r"\b\d{1,3}(?:,\d{3})+\b|\b\d+(?:\.\d+)?\b")
ENT_RE = re.compile(r"[A-Z][\w'’-]+(?:\s(?:of|van|de|the)?\s?[A-Z][\w'’-]+)*")
STOP_ENT = {"The", "It", "Its", "In", "He", "She", "They", "This", "These", "Each", "Most", "After", "Climbers"}


ABBREV_RE = re.compile(
    r"\b(?:Bros|Inc|Ltd|Co|Corp|Dr|Mr|Mrs|Ms|Prof|St|Mt|vs|No|Jr|Sr|Gen|Col|Lt|Sgt|Capt|Rev|Hon|etc|approx)\.|\b[A-Z]\.(?=\s?[A-Z])|\b(?:[A-Z]\.){2,}")
_DOT = "\u2024"  # placeholder so abbreviations do not end a sentence


def sentences(text):
    text = re.sub(r"\([^)]*\)", "", text)
    text = ABBREV_RE.sub(lambda m: m.group(0).replace(".", _DOT), text)
    out = []
    for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text.replace("\n", " ")):
        s = re.sub(r"\s+", " ", s).replace(_DOT, ".").strip()
        if 40 <= len(s) <= 260:
            out.append(s)
    return out


def etype(e):
    """Rough type of a capitalised phrase, so wrong options are the same kind of thing as the answer."""
    words = e.split()
    if e in MONTHS:
        return "month"
    if any(w in PLACE_WORDS for w in words):
        return "place"
    if any(w in ORG_WORDS for w in words):
        return "org"
    if 2 <= len(words) <= 3 and all(w[0].isupper() for w in words if w not in ("of", "van", "de", "the")):
        return "person"
    return "other"


def same_type(ans, pool, sentence):
    """Pool filtered to the answer's type; never offers a month for a non-month blank, never
    offers a phrase that already appears in the question sentence."""
    t = etype(ans)
    ok = [e for e in pool if e not in sentence and (t == "month") == (e in MONTHS)]
    typed = [e for e in ok if etype(e) == t]
    if t != "other":
        return typed  # person/place/org answers only get same-kind options (the generic pools top them up)
    return typed


def _rng(topic, kind, i=0):
    return random.Random(f"{topic.id}-{kind}-{i}")


def _shuffle(options, answer, rng):
    opts = options[:]
    rng.shuffle(opts)
    return opts, opts.index(answer)


def entities(sentence, title_words):
    found = []
    for m in ENT_RE.finditer(sentence):
        e = re.sub(r"['’]s$", "", m.group(0))
        if m.start() == 0 or e in STOP_ENT or e.split()[0] in STOP_ENT:
            continue
        if any(w.lower() in title_words for w in e.split()):
            continue
        found.append(e)
    return found


def _fmt_like(original, value):
    if "." in original:
        return f"{value:.1f}"
    return f"{int(round(value)):,}" if "," in original else str(int(round(value)))


def numeric_distractors(num, level, rng):
    """level 1 = far away (easy), 3 = close (hard)."""
    val = float(num.replace(",", ""))
    is_year = "," not in num and "." not in num and 1000 <= val <= 2100
    if is_year:
        offsets = {1: (15, 30, 45), 2: (5, 10, 15), 3: (1, 2, 3)}[level]
        cands = []
        for o in offsets:
            c = val + rng.choice((-1, 1)) * o
            if not 1000 <= c <= 2100:  # keep plausible years
                c = val - o if c > val else val + o
            cands.append(c)
    else:
        factors = {1: (0.1, 5, 10), 2: (0.5, 2, 3), 3: (0.9, 1.1, 1.25)}[level]
        cands = [val * f for f in factors]
    out = []
    for c in cands:
        s = _fmt_like(num, c)
        if s != num and s not in out:
            out.append(s)
    return out


def _mk(quiz, i, **kw):
    kw.setdefault("position", i)
    return Question.objects.create(quiz=quiz, **kw)


def build_cloze(topic, quiz):
    title_words = {w.lower() for w in topic.title.replace("(", " ").replace(")", " ").split()}
    own = []
    for s in sentences(topic.extract):
        own += entities(s, title_words)
    other = _other_entities(topic)
    made = 0
    for s in sentences(topic.extract):
        ents = entities(s, title_words)
        if not ents or made >= QUIZ_POOL:
            continue
        ans = max(ents, key=len)
        rng = _rng(topic, "cloze", made)
        same = same_type(ans, [e for e in dict.fromkeys(own) if e != ans and e not in ans and ans not in e], s)
        cross = same_type(ans, [e for e in other if e != ans], s)
        t = etype(ans)
        generic = [e for e in GENERIC_BY_TYPE.get(t if t in GENERIC_BY_TYPE else "other") + GENERIC_ENTITIES if e != ans and e not in s]
        if t == "month":
            generic = [m for m in MONTHS if m != ans]
        picks = (rng.sample(same, min(len(same), 3)) if len(same) >= 3 else same)
        level = 3 if len(picks) >= 3 else 2 if cross else 1
        for pool in (cross, generic):
            for e in rng.sample(pool, len(pool)):
                if len(picks) >= 3:
                    break
                if e not in picks:
                    picks.append(e)
        picks = picks[:3]
        opts, idx = _shuffle(picks + [ans], ans, rng)
        _mk(quiz, made, text=s.replace(ans, "_____", 1), options=opts, correct_index=idx,
            explanation=f"Source sentence: “{s}”", source_url=topic.page_url, source_quote=s, difficulty=level)
        made += 1
    return made


def build_numbers(topic, quiz):
    made = 0
    for s in sentences(topic.extract):
        nums = NUM_RE.findall(s)
        if not nums or made >= QUIZ_POOL:
            continue
        ans = max(nums, key=len)
        level = (made % 3) + 1
        rng = _rng(topic, "numbers", made)
        d = numeric_distractors(ans, level, rng)
        if len(d) < 3:
            continue
        opts, idx = _shuffle(d[:3] + [ans], ans, rng)
        _mk(quiz, made, text=s.replace(ans, "_____", 1), options=opts, correct_index=idx,
            explanation=f"The source says {ans}: “{s}”", source_url=topic.page_url, source_quote=s, difficulty=level)
        made += 1
    return made


def build_truefalse(topic, quiz):
    made = 0
    for s in sentences(topic.extract):
        nums = NUM_RE.findall(s)
        if not nums or made >= QUIZ_POOL:
            continue
        ans = max(nums, key=len)
        rng = _rng(topic, "tf", made)
        make_false = made % 2 == 1
        level = 2
        text = s
        if make_false:
            level = 1 + (made // 2) % 3
            d = numeric_distractors(ans, level, rng)
            if not d:
                continue
            text = s.replace(ans, d[0], 1)
        correct = "False" if make_false else "True"
        expl = (f"The source says {ans}, so this statement was altered: “{s}”" if make_false
                else f"This matches the source: “{s}”")
        _mk(quiz, made, text=text, options=["True", "False"], correct_index=0 if correct == "True" else 1,
            explanation=expl, source_url=topic.page_url, source_quote=s, difficulty=level)
        made += 1
    return made


def build_clue(topic, quiz):
    others = [t for t in _other_titles(topic)] or []
    made = 0
    pattern = re.compile("|".join(re.escape(w) for w in sorted(
        {topic.title, topic.title.split(" (")[0], topic.title.split(" (")[0].split()[-1]}, key=len, reverse=True)), re.I)
    for i, s in enumerate(sentences(topic.extract)):
        if made >= QUIZ_POOL:
            break
        masked = pattern.sub("_____", s)
        if masked == s and i > 0:
            masked = s  # no title in the sentence: still a valid clue
        rng = _rng(topic, "clue", made)
        pool = [t for t in others if t != topic.title]
        generic = [t for t in GENERIC_TITLES if t != topic.title]
        picks = rng.sample(pool, min(3, len(pool)))
        level = 2 if len(picks) == 3 else 1
        for t in rng.sample(generic, len(generic)):
            if len(picks) >= 3:
                break
            if t not in picks:
                picks.append(t)
        opts, idx = _shuffle(picks + [topic.title], topic.title, rng)
        _mk(quiz, made, text=f"Which topic does this clue describe?\n“{masked}”", options=opts, correct_index=idx,
            explanation=f"The clue comes from the article “{topic.title}”: “{s}”", source_url=topic.page_url,
            source_quote=s, difficulty=min(3, 1 + i // 2) if level == 2 else 1)
        made += 1
    return made


def build_picture(topic, quiz):
    """Needs images: the topic thumbnail and optional captioned media."""
    made = 0
    if not topic.image_url:
        quiz.note = "No picture available for this topic."
        quiz.save()
        return 0
    others = [(t.title, t.image_url) for t in _other_topics(topic) if t.image_url]
    decoy_titles = [t for t, _ in others]
    generic = [t for t in GENERIC_TITLES]
    rng = _rng(topic, "pic", 0)
    # 1) picture -> title
    titles = rng.sample(decoy_titles, min(3, len(decoy_titles)))
    level = 2 if len(titles) == 3 else 1
    for t in generic:
        if len(titles) >= 3:
            break
        titles.append(t)
    opts, idx = _shuffle(titles[:3] + [topic.title], topic.title, rng)
    _mk(quiz, made, text="Which topic does this picture belong to?", image_url=topic.image_url, options=opts,
        correct_index=idx, explanation=f"The picture is the lead image of the article “{topic.title}”.",
        source_url=topic.page_url, source_quote=topic.title, difficulty=level)
    made += 1
    # 2) title -> picture (image options) needs 3 decoy pictures
    decoys = [u for _, u in others]
    if len(decoys) < 3:
        decoys += [u for t, u in SAMPLE_POOL_IMAGES.items() if t != topic.title and u != topic.image_url and u not in decoys]
    decoys = [u for u in decoys if u != topic.image_url]
    if len(decoys) >= 3:
        r2 = _rng(topic, "pic", 1)
        picks = r2.sample(decoys, 3)
        opts, idx = _shuffle(picks + [topic.image_url], topic.image_url, r2)
        _mk(quiz, made, text=f"Which picture belongs to “{topic.title}”?", option_type="image", options=opts,
            correct_index=idx, explanation="The correct picture is the lead image of the article.",
            source_url=topic.page_url, source_quote=topic.title, difficulty=2)
        made += 1
    # 3) captioned media -> choose the real caption
    caps = [m["caption"] for m in topic.media]
    for m in topic.media:
        r3 = _rng(topic, "cap", made)
        wrong = [c for c in caps if c != m["caption"]]
        wrong += [f"A photo related to {t}." for t in decoy_titles] + [f"A photo related to {t}." for t in generic]
        wrong = list(dict.fromkeys(wrong))
        picks = r3.sample(wrong, 3)
        opts, idx = _shuffle(picks + [m["caption"]], m["caption"], r3)
        _mk(quiz, made, text="Which caption belongs to this picture?", image_url=m["url"], options=opts,
            correct_index=idx, explanation="Caption taken from the Wikipedia article.", source_url=topic.page_url,
            source_quote=m["caption"], difficulty=3)
        made += 1
    return made


def _other_topics(topic):
    from .models import Topic
    return list(Topic.objects.exclude(id=topic.id).exclude(materials_status="pending"))


def _other_titles(topic):
    return [t.title for t in _other_topics(topic)]


def _other_entities(topic):
    out = []
    for t in _other_topics(topic):
        tw = {w.lower() for w in t.title.split()}
        for s in sentences(t.extract):
            out += entities(s, tw)
    return list(dict.fromkeys(out))


BUILDERS = [
    ("cloze", "Fill the blank", build_cloze),
    ("numbers", "Numbers & dates", build_numbers),
    ("truefalse", "True or false", build_truefalse),
    ("picture", "Guess by picture", build_picture),
    ("clue", "Name the topic", build_clue),
]


def generate_quizzes(topic, kinds=None):
    """Create the five quizzes for a topic. Existing quizzes of a kind are kept
    unless none of their questions was touched by an editor."""
    for pos, (kind, label, fn) in enumerate(BUILDERS):
        if kinds and kind not in kinds:
            continue
        quiz, _ = Quiz.objects.get_or_create(topic=topic, kind=kind,
                                             defaults={"title": f"{label}: {topic.title}", "position": pos})
        if quiz.questions.filter(edited=True).exists():
            continue
        quiz.questions.all().delete()
        quiz.note = ""
        if kind == "picture" and topic.media_status == "failed":
            quiz.note = "Media failed to load, so this quiz has no pictures. Use “Retry media”."
            quiz.save()
            continue
        n = fn(topic, quiz)
        if llm.enabled() and kind in ("cloze", "numbers"):
            polish(quiz)
        if n == 0 and not quiz.note:
            quiz.note = "Not enough material in the source text for this mechanic."
        quiz.save()


def polish(quiz):
    """Optional: let the LLM reword blank-sentence questions. Answer/options/source stay as generated."""
    for q in quiz.questions.all():
        new = llm.reword_question(q.text, q.correct_text)
        if new:
            q.text = new
            q.explanation = q.explanation + " (Question wording by AI; the answer comes from the source sentence.)"
            q.save()
