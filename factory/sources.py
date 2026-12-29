"""Real sources: Wikimedia (free, no API key).

  * most-viewed articles : wikimedia.org/api/rest_v1/metrics/pageviews/top/...
  * article text         : en.wikipedia.org/w/api.php?action=query&prop=extracts
  * summary + thumbnail  : en.wikipedia.org/api/rest_v1/page/summary/<title>
  * media + captions     : en.wikipedia.org/api/rest_v1/page/media-list/<title>

Every network failure becomes a SourceError(stage, message) so the UI can show
*which* stage failed and offer Retry. Tests replace `http_json` / `url_ok`.
"""
import datetime as dt
import time
from urllib.parse import quote

import requests

UA = "QuizFactoryPrototype/0.1 (educational prototype)"
TOP_URL = "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{y}/{m:02d}/{d:02d}"
SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/{t}"
MEDIA_URL = "https://en.wikipedia.org/api/rest_v1/page/media-list/{t}"
API_URL = "https://en.wikipedia.org/w/api.php"
SKIP_PREFIXES = ("Special:", "Wikipedia:", "Portal:", "File:", "Category:", "Help:", "Talk:", "Template:", "User:")
SKIP_TITLES = {"Main_Page", "-"}


class SourceError(Exception):
    def __init__(self, stage, message):
        super().__init__(message)
        self.stage = stage
        self.message = message


def http_json(url, params=None, retries=2, timeout=8):
    """GET -> parsed JSON, retrying transient failures with a short backoff."""
    last = None
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=timeout)
            if r.status_code == 404:
                raise SourceError("materials", f"Not found (404): {url}")
            r.raise_for_status()
            return r.json()
        except SourceError:
            raise
        except (requests.RequestException, ValueError) as exc:
            last = exc
            time.sleep(0.4 * (attempt + 1))
    raise SourceError("materials", f"Request failed after {retries + 1} tries ({type(last).__name__}: {str(last)[-90:]})")


def url_ok(url, timeout=6):
    """Is this image URL reachable? (local /static/ URLs are checked by the caller.)"""
    try:
        r = requests.head(url, headers={"User-Agent": UA}, timeout=timeout, allow_redirects=True)
        return r.status_code < 400
    except requests.RequestException:
        return False


def fetch_trending(limit=8, today=None):
    """Most-viewed English Wikipedia articles of the latest day that has data."""
    today = today or dt.date.today()
    last_err = None
    for back in (1, 2, 3):
        day = today - dt.timedelta(days=back)
        try:
            data = http_json(TOP_URL.format(y=day.year, m=day.month, d=day.day), retries=1)
        except SourceError as exc:
            last_err = exc
            continue
        articles = (data.get("items") or [{}])[0].get("articles", [])
        out = []
        for a in articles:
            t = a.get("article", "")
            if t in SKIP_TITLES or t.startswith(SKIP_PREFIXES) or ":" in t:
                continue
            out.append({"wiki_title": t, "title": t.replace("_", " "), "rank": a.get("rank"),
                        "views": a.get("views"), "date": day})
            if len(out) >= limit:
                break
        if out:
            return out
    raise SourceError("materials", f"Could not load the most-viewed list: {last_err.message if last_err else 'empty'}")


def fetch_materials(wiki_title):
    """Summary, description, thumbnail, page URL and plain-text article intro."""
    s = http_json(SUMMARY_URL.format(t=quote(wiki_title, safe="")))
    page_url = ((s.get("content_urls") or {}).get("desktop") or {}).get("page") or \
        f"https://en.wikipedia.org/wiki/{quote(wiki_title)}"
    text = s.get("extract", "")
    try:
        q = http_json(API_URL, params={"action": "query", "prop": "extracts", "explaintext": 1,
                                       "exsectionformat": "plain", "redirects": 1, "format": "json",
                                       "titles": wiki_title.replace("_", " ")})
        pages = (q.get("query") or {}).get("pages") or {}
        full = next(iter(pages.values()), {}).get("extract", "")
        if full:
            text = full[:3000]
    except SourceError:
        pass  # the summary alone is enough to continue
    if not text:
        raise SourceError("materials", "The article has no text to build questions from.")
    thumb = (s.get("originalimage") or s.get("thumbnail") or {}).get("source", "")
    return {"title": s.get("title") or wiki_title.replace("_", " "), "description": s.get("description", ""),
            "summary": s.get("extract", ""), "extract": text, "image_url": thumb, "page_url": page_url}


def fetch_media(wiki_title, main_image=""):
    """Up to 3 captioned images (+ checks that the main image is reachable)."""
    try:
        data = http_json(MEDIA_URL.format(t=quote(wiki_title, safe="")), retries=1)
    except SourceError as exc:
        raise SourceError("media", exc.message)
    items = []
    for it in data.get("items", []):
        if it.get("type") != "image" or not it.get("showInGallery", True):
            continue
        cap = ((it.get("caption") or {}).get("text") or "").strip()
        src = (it.get("original") or {}).get("source") or ""
        if not src and it.get("srcset"):
            src = it["srcset"][-1]["src"]
        if src.startswith("//"):
            src = "https:" + src
        if not cap or not src or src.lower().endswith(".svg") or len(cap) < 15:
            continue
        items.append({"url": src, "caption": cap[:200]})
        if len(items) == 3:
            break
    probe = main_image or (items[0]["url"] if items else "")
    if probe and probe.startswith("http") and not url_ok(probe):
        raise SourceError("media", f"Image could not be loaded: {probe}")
    return items


def why_popular_text(rank, views, date, description, page_url):
    parts = []
    if rank:
        parts.append(f"Ranked #{rank} among the most-viewed English Wikipedia articles on {date}"
                     + (f" with {views:,} views." if views else "."))
    if description:
        parts.append(f"Wikipedia describes it as: {description}.")
    parts.append("Wikipedia does not publish a reason for a traffic spike, so this is the measured signal only; "
                 f"see the article's history/talk page for context: {page_url}")
    return " ".join(parts)
