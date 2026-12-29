# AI usage history

This file records how an AI assistant (Claude, in the Claude app with a code sandbox and a browser connection) was used to build this prototype. It is a curated log written from the working session, **not a raw chat export**: the same chat also contains unrelated private job-search material (CVs, profile edits), so only the Quiz Factory part is summarised here. The raw Quiz Factory messages can be provided on request.

## Who did what
- **Me (Max):** received the task, pasted the specification, decided scope and direction, ran the app on my own computer, tested live Wikipedia, judged the design, and pushed the repository.
- **AI:** wrote the first version of the code and tests, the JSON API and the React interface, ran them in a sandbox, took screenshots, and proposed fixes. It could not reach Wikipedia from its sandbox, so every live-data check below was done on my machine.

## Timeline

### 1. First build (Django, server-rendered)
- **My prompt (translated):** pasted the task specification files and asked to finish the task ("finish item 1").
- **AI output:** Django 5 + SQLite project: models for Topic, Quiz, Question, Attempt, Answer and adaptation state; Wikipedia source module (most-viewed list, article text, summary, media list); rule-based generator with five quiz kinds (fill the blank, numbers and dates, true or false, guess by picture, name the topic); adaptation module; templates; 21 offline tests; README; screenshots.
- **Decisions the AI made and explained:** rule-based generation instead of an LLM so every question is traceable to one source sentence; "why popular" shows only the measured signal because Wikipedia does not publish reasons; errors per pipeline stage with a Retry button; offline sample data because the sandbox had no internet.

### 2. Review of the result
- **My prompt (translated):** "Is it good, or just ordinary?"
- **AI answer (honest verdict):** working and correct, but only "better than average": live Wikipedia untested, formulaic questions, plain UI, one global player level.
- **My prompt (translated):** "What do we do?" → AI added an optional LLM mode (Gemini, free key, off by default). It only rewords questions and adds a labelled note; it never picks answers, and output that leaks the answer is rejected. Tested with a mocked model only, no real key was used.

### 3. Live test on my machine, bugs found
I ran the app locally and pressed "Fetch trending from Wikipedia". Live data worked, and showed three problems that the offline fixtures had hidden:
1. **Sentences cut at abbreviations** ("J. K. Rowling", "Warner Bros. Pictures") produced fragment questions. Fixed in `generator.sentences()` with an abbreviation guard and a regression test.
2. **Absurd year options** (2141, 1621, "November 1904"). Fixed: year distractors stay in a plausible range, tests added.
3. **Weak wrong options** in fill-the-blank questions (a month offered for a place blank, overlapping answers like "Caribbean" vs "Latin America"). Fixed: options are now the same kind of thing as the answer (month, place, person, organisation) and never a phrase already in the sentence; tests added.

### 4. Interface
- **My feedback (translated):** the UI looks like an AI-made site; then "add CSS and React, make it nicer, and the content sits in the middle".
- **AI work:** first a restyle of the server-rendered pages, which I rejected; then a React interface (Vite build, committed into Django's static folder so no Node is needed to run) with a sidebar layout, full-width editor, a play screen with a live level gauge, and a JSON API (`factory/api.py`) that reuses the same pipeline and adaptation code. The classic interface stays at `/`.
- **My request:** "use it yourself and see whether there are errors." The AI drove my browser on `localhost`, fetched live topics, generated quizzes for six real topics, scanned about 150 questions for odd starts, duplicate options and broken years, and played a round. It found no errors and reported the remaining weak spot (distractor quality), which became fix 3 above.

## What was verified, and how
- `python manage.py test`: 27 offline tests (sources with fixtures, pipeline failure and retry, generator, adaptation, LLM mocked, API round trip, regression tests for the bugs above).
- End-to-end browser run of the React interface with Playwright (no console errors) and a manual live run in my own browser with real Wikipedia data.

## What was not verified
- The Gemini mode with a real key (mocked only).
- Phone-sized layout with live data (checked with sample data only).
- Question quality beyond rule-based checks: some blanks are still awkward, which is what the editor step is for.

## Rules I set for the AI
No API keys, passwords or personal data in the repository; only free services; every claim about what was tested must match what was actually run.
