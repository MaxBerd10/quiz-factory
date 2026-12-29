"""Optional LLM layer (Google Gemini, free tier). OFF unless GEMINI_API_KEY is set.

Safety rules (the generator stays the source of truth for facts):
  * the LLM only REWORDS a question whose answer and options are already fixed by the rule-based
    generator from a source sentence; it never picks the answer;
  * its output is accepted only if it passes checks (non-empty, short, does not leak the answer);
    otherwise the rule-based wording is kept;
  * any network/JSON/key error -> silently fall back (the app works without the key);
  * "why popular" text is written ONLY from the supplied article text and labelled "AI-written".
Get a free key: https://aistudio.google.com/apikey  ->  export GEMINI_API_KEY=...   (never commit it)
"""
import json
import os

import requests

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"


def enabled():
    return bool(os.environ.get("GEMINI_API_KEY"))


def _call(prompt, timeout=15):
    """Return parsed JSON object from the model, or None on any failure."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    try:
        r = requests.post(URL.format(m=MODEL), timeout=timeout,
                          headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                          json={"contents": [{"parts": [{"text": prompt}]}],
                                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3}})
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def reword_question(sentence_with_blank, answer):
    """Natural-language question for a fill-the-blank sentence, or None."""
    data = _call(
        "Rewrite the fill-in-the-blank sentence below as ONE clear quiz question in English. "
        "Do not add facts that are not in the sentence. Do NOT reveal the answer. "
        f'Return JSON {{"question": "..."}}.\nSentence: {sentence_with_blank}\nHidden answer: {answer}')
    q = (data or {}).get("question")
    if not isinstance(q, str):
        return None
    q = q.strip()
    if not q or len(q) > 300 or answer.lower() in q.lower() or "_____" in q:
        return None
    return q


def why_popular(title, extract, rank, views):
    """2-sentence explanation grounded ONLY in the article text, or None."""
    data = _call(
        "Using ONLY the article text below, write at most two sentences explaining why this topic could "
        "interest many readers. If the text gives no reason, say that the reason is not stated. "
        f'Return JSON {{"text": "..."}}.\nTitle: {title}\nRank by views: {rank}, views: {views}\nArticle text:\n{extract[:2500]}')
    t = (data or {}).get("text")
    return t.strip()[:500] if isinstance(t, str) and t.strip() else None
