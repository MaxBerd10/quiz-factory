# Quiz Factory (test-task prototype)

Django + SQLite app. An editor picks a trending topic, the system builds **five quizzes**, the editor fixes questions and marks them *ready*, players play, and the system **adapts** to answers and feedback.

## Run
```bash
pip install "Django>=5.1,<6" requests
python manage.py migrate
python manage.py runserver        # http://localhost:8000
python manage.py test             # 25 offline tests
```
No API keys needed, no paid services, no `.env` (an optional free Gemini key is described below). (`DJANGO_SECRET_KEY` is optional; the built-in dev value protects nothing.)

## Interfaces
- **React interface (main): http://localhost:8000/** — sidebar layout, full-width editor, play screen with a live level gauge. It talks to a small JSON API (`factory/api.py`) that reuses the same pipeline and adaptation code. The built files are committed (`factory/static/factory/app/`), so running the project needs **no Node**.
- **Classic interface: http://localhost:8000/classic/** — server-rendered Django templates, works without JavaScript.
- To change the React source: `cd frontend && npm install && npm run build` (output goes to Django's static folder). `npm run dev` runs a dev server that proxies `/api` to Django.

## Check the main scenario (≈2 min)
1. **Editor** → *Fetch trending from Wikipedia* (or *Load sample data* offline).
2. Open a topic → *Load materials* (live only) → see source text, picture, popularity, "why popular".
3. *Generate 5 quizzes* → five quizzes appear as **draft**.
4. *Mark all ready* on a quiz → **Play** → Start → answer questions; after each answer the page shows the source link and how your level changed.
5. Back in Editor: *Edit* a question, change text/answer, tick *Ready* → Save → play again: the edit is shown.
6. **Adaptation** page: parameters, change log, *Reset*.

## Data and external services
Free Wikimedia endpoints, no key: most-viewed list (`wikimedia.org/api/rest_v1/metrics/pageviews/top`), article text (`en.wikipedia.org/w/api.php`, `prop=extracts`), summary/thumbnail (`/page/summary`), images+captions (`/page/media-list`). Code: `factory/sources.py`. Failures (timeout, 403, 404, unreachable image) become a visible stage error with **Retry**.
**Offline sample data** (`factory/sample_data.py`): 6 short texts + 6 schematic SVGs drawn for this project. Rank/views there are illustrative and labelled *sample*. To use real data just press *Fetch trending from Wikipedia* on a machine with internet.

## Logic
* Stages per topic, shown as chips: **materials → media → quiz generation** (`pending/ok/failed` + message). Questions: **draft / ready**; quizzes show empty/draft/partial/ready. Media failure does not block text quizzes; the picture quiz shows why it is empty.
* Generator (`factory/generator.py`) is rule-based, deterministic, uses only article sentences. Five quizzes, four mechanics: fill-the-blank (text MCQ), numbers & dates (text MCQ), true/false, guess-by-picture (picture→title, title→picture options, caption→picture), name-the-topic clue. Every question stores the **source sentence + article link**, shown in editor, feedback and results. False statements change only the number in a real sentence and the explanation says so. Difficulty is a rule: nearer distractors / same-article distractors = harder.
* "Why popular": the measured signal (rank, views, date, Wikipedia description). Wikipedia does not publish reasons, and the app says so rather than inventing one.
* Regenerate never overwrites a quiz containing a human-edited question.
* **Optional LLM mode (Gemini, free tier)** — off by default. Get a free key at https://aistudio.google.com/apikey and run `export GEMINI_API_KEY=...` (never commit it; no key is in this repo). With a key: (1) fill-the-blank and numbers questions are *reworded* into natural questions, (2) the "why popular" box gets a 2-sentence AI note written only from the article text and labelled as AI. The LLM never chooses answers or options and its output is rejected if it leaks the answer; on any error the rule-based wording is kept. Code: `factory/llm.py`. Tested with a mocked model only (no real key was available), so check it once with your key.

## Adaptation (`factory/adaptation.py`)
* **Signals:** player answer correct/wrong; player "too easy/too hard"; editor "too easy/too hard" on a question.
* **Initial parameters:** level 2.0 (range 1–3), +0.3 per correct, −0.5 per wrong, ±0.5 per feedback button. Per-question difficulty 1–3 from the generator.
* **Change rules:** next question = unanswered *ready* question with difficulty closest to level. Editor feedback changes that question's difficulty by ±1 (clamped).
* **Never changed automatically:** question text, answers, sources — verified facts stay with the editor.
* **Where stored:** table `AdaptationState` (one row) + `AdaptationEvent` (log); per-question `difficulty`. Level is global (single-player prototype, no login).
* **Influence shown:** after each answer (level before→after, next difficulty), and on the Adaptation page (parameters, log, counts by difficulty).
* **Reset:** *Reset adaptation* button (restores initial values, clears log). Editor difficulty labels are not reset.

## Limitations
* Live Wikipedia calls were **not run in the build sandbox** (network blocked: the app correctly showed the error + Retry, see `screenshots/02`). Live parsing is tested against fixtures shaped like the API responses; check it once on a networked machine.
* English Wikipedia only; entity detection is regex-based, so some blanks are awkward — that is what the editor is for. No auth, single global player level, synchronous fetching (a few seconds), real publishing not implemented.

## Layout
`factory/` models, sources, pipeline, generator, adaptation, views, templates; `screenshots/`; `AI_HISTORY.md` placeholder (see below).
