"""
Research module: fetches deep web intelligence about a startup idea using the
Exa Search API, and extracts real competitor company names from the results.

Why Exa over Tavily
-------------------
Exa is a neural search engine designed for AI pipelines. Key advantages:

  * Full page text  — ``contents.text`` returns up to N characters of the actual
                       page body, not just a short snippet. Gives Claude far more
                       signal per result to reason about competitors and gaps.

  * Query-targeted highlights — ``contents.highlights`` uses Exa's own model to
                                  extract the 2-5 sentences most relevant to the
                                  search query from each page.  High-signal, low-noise.

  * Page summary    — ``contents.summary`` returns a clean one-paragraph abstract
                       of each page's content.

  * Search types    — ``type="auto"`` lets Exa pick neural vs keyword vs deep
                       reasoning per query; ``type="deep"`` forces thorough analysis.

  * Recency filters — ``start_published_date`` scopes results to recent coverage
                       so gap analysis reflects the current state of the market.

Extraction strategy (two-tier, unchanged):
  1. AI-powered  — Claude Haiku reads result digests and returns only real company names.
  2. Heuristic   — domain/title parsing fallback when Claude is unavailable.
"""

import json
import re
from urllib.parse import urlparse
from typing import Any, Dict, List, Optional

from exa_py import Exa

from ..config import CLAUDE_KEY, EXA_KEY
from ..utils.claude_client import call_claude
from ..utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Exa content request configuration
# ---------------------------------------------------------------------------

# Used for all competitor / market queries
_CONTENTS_RICH: Dict[str, Any] = {
    "text": {"maxCharacters": 3000},       # full page body (up to 3 k chars)
    "highlights": {
        "numSentences": 4,                 # 4 most relevant sentences per highlight group
        "highlightsPerUrl": 3,             # up to 3 highlight groups per page
    },
    "summary": True,                       # one-paragraph page abstract
}

# Used for failure / shutdown queries — text budget kept tight to stay fast
_CONTENTS_FAILURE: Dict[str, Any] = {
    "text": {"maxCharacters": 4000},       # more text: shutdown narratives need context
    "highlights": {
        "numSentences": 5,
        "highlightsPerUrl": 4,
    },
    "summary": True,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def fetch_search_results(idea: str) -> List[Dict[str, Any]]:
    """
    Run a single Exa search for startups and companies related to an idea.

    Kept for backward compatibility.  The pipeline now calls :func:`multi_fetch`
    directly, but this function is still usable for simple one-shot lookups.

    Args:
        idea: Startup idea string.

    Returns:
        List of normalised result dicts (url, title, content, score, published_date).

    Raises:
        ValueError: If EXA_KEY is not configured.
    """
    if not EXA_KEY:
        raise ValueError(
            "EXA_SEARCH_API is not configured. "
            "Add it to backend/.env and restart the server."
        )

    logger.info("Exa single search for idea: '%s'", idea)
    client = Exa(api_key=EXA_KEY)

    query = f"startups companies similar to {idea} competitors market"
    response = client.search(
        query,
        num_results=10,
        type="auto",
        contents=_CONTENTS_RICH,
    )

    results = [_normalize(r, query) for r in response.results]
    logger.info("Exa single search returned %d results", len(results))
    return results


def multi_fetch(
    queries: List[str],
    max_per_query: int = 8,
) -> List[Dict[str, Any]]:
    """
    Execute multiple targeted Exa searches and return a rich, deduplicated result set.

    Each query is run independently so different angles (competitor discovery,
    failure analysis, market sizing) get search parameters tuned to their intent.
    Results are merged and deduplicated on URL.

    Search configuration per query type:
      - Failure / shutdown queries  → ``type="deep"``, larger text budget
      - All other queries           → ``type="auto"``, standard rich content

    Args:
        queries:       List of search query strings (from :func:`fragmenter.fragment_idea`).
        max_per_query: Maximum results per query (default 8).

    Returns:
        Deduplicated list of normalised result dicts, ordered by first appearance.

    Raises:
        ValueError: If EXA_KEY is not configured.
    """
    if not EXA_KEY:
        raise ValueError(
            "EXA_SEARCH_API is not configured. "
            "Add it to backend/.env and restart the server."
        )

    if not queries:
        logger.warning("multi_fetch called with empty query list")
        return []

    client = Exa(api_key=EXA_KEY)
    seen_urls: set = set()
    all_results: List[Dict[str, Any]] = []

    for idx, query in enumerate(queries, start=1):
        logger.info("  [%d/%d] Exa search: '%s'", idx, len(queries), query[:80])

        # Use deeper settings and bigger text budget for failure/shutdown queries
        is_failure_query = any(
            kw in query.lower()
            for kw in ("fail", "shut", "dead", "bankrupt", "closed", "pivot", "acqui")
        )
        search_type = "deep" if is_failure_query else "auto"
        contents = _CONTENTS_FAILURE if is_failure_query else _CONTENTS_RICH

        try:
            response = client.search(
                query,
                num_results=max_per_query,
                type=search_type,
                contents=contents,
            )

            batch = [_normalize(r, query) for r in response.results]
            new_count = 0
            for result in batch:
                url = result["url"]
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    all_results.append(result)
                    new_count += 1

            logger.info(
                "  Query %d (%s): %d results (%d new after dedup)",
                idx, search_type, len(batch), new_count,
            )

        except Exception as exc:
            logger.warning("  Query %d failed ('%s'): %s", idx, query[:60], exc)

    logger.info(
        "multi_fetch complete: %d queries -> %d deduplicated results",
        len(queries), len(all_results),
    )
    return all_results


def fetch_forum_insights(
    competitors: List[str],
    idea: str,
    max_per_competitor: int = 4,
) -> List[Dict[str, Any]]:
    """
    Run a second wave of Exa searches targeting community/forum platforms to find
    real user complaints and pain-points about the competitors and the idea space.

    Targets: Reddit, HackerNews, ProductHunt, Quora, Trustpilot.

    Args:
        competitors:         Flat list of competitor names (top-3 used for targeted queries).
        idea:                Original startup idea string (used for the broad query).
        max_per_competitor:  Maximum Exa results per query (default 4).

    Returns:
        Deduplicated list of normalised result dicts tagged with ``"source": "forum"``.

    Raises:
        ValueError: If EXA_KEY is not configured.
    """
    if not EXA_KEY:
        raise ValueError(
            "EXA_SEARCH_API is not configured. "
            "Add it to backend/.env and restart the server."
        )

    _FORUM_DOMAINS = [
        "reddit.com",
        "news.ycombinator.com",
        "producthunt.com",
        "quora.com",
        "trustpilot.com",
    ]

    # Build query list: one broad idea query + one per top-3 competitor
    queries: List[str] = [f"{idea} user problems frustrations complaints"]
    for name in competitors[:3]:
        queries.append(f"{name} problems user complaints")

    # Gap-focused queries to uncover market loopholes and underserved segments
    queries.append(f"{idea} gap in market underserved opportunity")
    for name in competitors[:3]:
        queries.append(f"{name} limitation gap missing feature users switching")

    client = Exa(api_key=EXA_KEY)
    seen_urls: set = set()
    forum_results: List[Dict[str, Any]] = []

    for idx, query in enumerate(queries, start=1):
        logger.info("  [forum %d/%d] Exa search: '%s'", idx, len(queries), query[:80])
        try:
            response = client.search(
                query,
                num_results=max_per_competitor,
                type="auto",
                include_domains=_FORUM_DOMAINS,
                contents=_CONTENTS_RICH,
            )

            batch = [_normalize(r, query) for r in response.results]
            new_count = 0
            for result in batch:
                url = result["url"]
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    result["source"] = "forum"
                    forum_results.append(result)
                    new_count += 1

            logger.info(
                "  Forum query %d: %d results (%d new after dedup)",
                idx, len(batch), new_count,
            )

        except Exception as exc:
            logger.warning("  Forum query %d failed ('%s'): %s", idx, query[:60], exc)

    logger.info(
        "fetch_forum_insights complete: %d queries -> %d deduplicated forum results",
        len(queries), len(forum_results),
    )
    return forum_results


def extract_competitors(results: List[Dict[str, Any]], idea: str = "") -> List[str]:
    """
    Extract a deduplicated list of real competitor company names from Exa results.

    Uses Claude AI when ``CLAUDE_KEY`` is configured (recommended) for accurate
    company name identification.  Falls back to heuristic domain/title parsing
    automatically if the AI call is unavailable or fails.

    Args:
        results: Normalised result dicts from :func:`multi_fetch`.
        idea:    Original startup idea string (required for AI extraction).

    Returns:
        Ordered, deduplicated list of up to 10 competitor name strings.
    """
    if CLAUDE_KEY and idea:
        logger.info("AI extraction enabled -- using Claude to identify real competitors")
        try:
            names = _extract_competitors_ai(results, idea)
            if names:
                logger.info("AI extraction succeeded: %d competitor(s) found", len(names))
                return names
            logger.info("AI extraction returned empty list -- falling back to heuristic")
        except Exception as exc:
            logger.warning("AI extraction failed (%s) -- falling back to heuristic", exc)
    else:
        logger.info("Claude key not set -- using heuristic competitor extraction")

    return _extract_competitors_heuristic(results)


# ---------------------------------------------------------------------------
# Exa result normalisation
# ---------------------------------------------------------------------------


def _normalize(result: Any, query: str) -> Dict[str, Any]:
    """
    Convert an Exa ``Result`` object into our internal dict format.

    Content priority order (highest signal first):
      1. Query-targeted highlights  — most relevant sentences to the search query
      2. Page summary               — clean one-paragraph abstract from Exa
      3. Full page text (truncated) — fills remaining content budget

    The combined ``content`` field gives Claude Sonnet substantially more
    evidence per result compared to a short Tavily snippet.

    Args:
        result: Exa ``Result`` object.
        query:  The search query used (for logging context only).

    Returns:
        Dict with keys: ``url``, ``title``, ``content``, ``score``, ``published_date``.
    """
    highlights: List[str] = list(getattr(result, "highlights", None) or [])
    text: str = str(getattr(result, "text", None) or "").strip()
    summary: str = str(getattr(result, "summary", None) or "").strip()
    score_raw = getattr(result, "score", None)

    content_parts: List[str] = []

    # 1. Highlights — query-targeted, highest signal
    if highlights:
        content_parts.append("  [KEY EXCERPTS]  " + " | ".join(highlights[:5]))

    # 2. Summary — clean abstract
    if summary:
        content_parts.append("  [SUMMARY]  " + summary[:600])

    # 3. Full text — fill remaining budget (total cap ~3000 chars)
    budget_used = sum(len(p) for p in content_parts)
    remaining = max(0, 3000 - budget_used)
    if text and remaining > 150:
        content_parts.append("  [FULL TEXT]  " + text[:remaining])

    content = "\n".join(content_parts).strip()

    return {
        "url": str(result.url or ""),
        "title": str(result.title or ""),
        "content": content,
        "score": float(score_raw) if score_raw is not None else 0.0,
        "published_date": str(getattr(result, "published_date", "") or ""),
    }


# ---------------------------------------------------------------------------
# AI-powered extraction  (primary)
# ---------------------------------------------------------------------------


def _extract_competitors_ai(results: List[Dict[str, Any]], idea: str) -> List[str]:
    """
    Ask Claude Haiku to identify real company names from the Exa result digest.

    Builds a concise plain-text digest (title + URL + highlight excerpt) and
    sends it with a strict prompt that distinguishes genuine companies from
    editorial content, review sites, and informational pages.

    Args:
        results: Normalised Exa result dicts.
        idea:    Startup idea string (prompt context).

    Returns:
        List of up to 10 cleaned competitor name strings.
    """
    if not results:
        return []

    digest_lines: List[str] = []
    for idx, r in enumerate(results, start=1):
        title = r.get("title", "").strip()
        url = r.get("url", "").strip()
        # For extraction, just use the first 400 chars of content (fast pass)
        snippet = r.get("content", "").strip()[:400]
        digest_lines.append(
            f"[{idx}]\n"
            f"  Title  : {title}\n"
            f"  URL    : {url}\n"
            f"  Excerpt: {snippet}"
        )
    results_digest = "\n\n".join(digest_lines)

    prompt = (
        f'I searched the web for competitors to this startup idea: "{idea}"\n\n'
        "From the search results below, extract ONLY the names of real companies, "
        "startups, apps, or products that are direct competitors or market players.\n\n"
        "INCLUDE:\n"
        '  - Real company/product/app names (e.g. "Spotify", "SoundCloud", "Dropbox")\n'
        "  - Both large incumbents and smaller startups\n\n"
        "EXCLUDE:\n"
        '  - Article or listicle titles ("Top 10 Music Apps", "Best Free Downloads")\n'
        "  - News sites, tech blogs, review platforms (TechCrunch, Forbes, G2, Capterra)\n"
        "  - Wikipedia or encyclopaedic pages\n"
        "  - Generic category names or technology terms\n"
        "  - Duplicate entries (each company appears at most once)\n\n"
        "Rules:\n"
        "  - Return between 0 and 10 names\n"
        "  - Return ONLY a valid JSON array of strings -- no markdown, no explanation\n\n"
        f"Search Results:\n{results_digest}\n\n"
        'Output (JSON array only): ["Company1", "Company2", ...]'
    )

    raw: str = call_claude(prompt, max_tokens=512)
    logger.debug("Extraction raw response: %s", raw[:300])

    match = re.search(r"\[.*?\]", raw, re.DOTALL)
    if not match:
        logger.warning("Extraction response had no JSON array: %s", raw[:150])
        return []

    parsed = json.loads(match.group())
    if not isinstance(parsed, list):
        return []

    cleaned = [str(item).strip() for item in parsed if str(item).strip()]
    return cleaned[:10]


# ---------------------------------------------------------------------------
# Heuristic fallback extraction  (secondary)
# ---------------------------------------------------------------------------


def _extract_competitors_heuristic(results: List[Dict[str, Any]]) -> List[str]:
    """
    Derive competitor names from result titles and URLs using parsing rules.

    Fallback when Claude is unavailable.  Less accurate but requires no
    additional API calls.

    Args:
        results: Normalised result dicts.

    Returns:
        Ordered, deduplicated list of up to 10 competitor name strings.
    """
    logger.info("Running heuristic extraction on %d results", len(results))
    competitors: List[str] = []
    seen: set = set()

    for result in results:
        url: str = result.get("url", "")
        title: str = result.get("title", "")

        name = _name_from_title(title) or _name_from_url(url)

        if name and name.lower() not in seen:
            seen.add(name.lower())
            competitors.append(name)

        if len(competitors) >= 10:
            break

    logger.info("Heuristic identified %d unique competitor(s)", len(competitors))
    return competitors


# ---------------------------------------------------------------------------
# Private parsing helpers
# ---------------------------------------------------------------------------


def _name_from_title(title: str) -> str:
    """Extract a company name from common page title patterns."""
    if not title:
        return ""

    for sep in (" - ", " | ", " : ", " -- ", " / "):
        if sep in title:
            candidate = title.split(sep)[0].strip()
            if 2 <= len(candidate) <= 60 and not candidate.lower().startswith("http"):
                return _sanitize_name(candidate)

    stripped = title.strip()
    if 2 <= len(stripped) <= 40:
        return _sanitize_name(stripped)

    return ""


def _name_from_url(url: str) -> str:
    """Extract a capitalised company name from the domain of a URL."""
    if not url:
        return ""

    try:
        hostname: str = urlparse(url).netloc.lower()
        if hostname.startswith("www."):
            hostname = hostname[4:]

        parts = hostname.split(".")
        if not parts:
            return ""

        name = parts[0]
        _SKIP = {
            "com", "org", "net", "io", "co", "app", "blog", "news",
            "wiki", "github", "reddit", "linkedin", "twitter",
            "youtube", "medium", "forbes", "techcrunch",
        }
        if not name or name in _SKIP or len(name) < 2:
            return ""

        return name.capitalize()

    except Exception:
        return ""


def _sanitize_name(name: str) -> str:
    """Strip leading/trailing non-word punctuation from a name."""
    return re.sub(r"^[^\w]+|[^\w\s.&'-]+$", "", name).strip()
