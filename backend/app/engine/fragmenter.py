"""
Idea fragmenter: uses Claude Haiku to decompose a startup idea into a set of
distinct, complementary search queries.

Why fragmentation matters
-------------------------
A single query like "music sharing app" will surface only direct competitors.
Fragmentation generates additional angles:
  - Alternative phrasings of the same concept
  - The broader market category
  - Queries targeting failed/shutdown companies in the same space
  - Adjacent market entrants

This multi-angle approach gives the research module much richer raw material
to work with, which in turn improves competitor extraction and deep analysis.
"""

import json
import re
from typing import List

import anthropic

from ..config import CLAUDE_KEY
from ..utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def fragment_idea(idea: str) -> List[str]:
    """
    Decompose a startup idea into 4-6 targeted search queries.

    Uses Claude Haiku when available (fast, cheap, more intelligent).
    Falls back to two hard-coded template queries if the API call fails.

    Query types generated:
      1. Exact concept search
      2. Alternative phrasing of the same idea
      3. Broader market / category search
      4. Failed startups in this space
      5. Shutdown companies and their reasons

    Args:
        idea: Raw startup idea string provided by the user.

    Returns:
        List of 2-6 search query strings, deduplicated.
    """
    if CLAUDE_KEY:
        try:
            queries = _fragment_with_ai(idea)
            if queries:
                logger.info("AI fragmentation produced %d search angles", len(queries))
                return queries
            logger.warning("AI fragmentation returned empty list, using fallback queries")
        except Exception as exc:
            logger.warning("AI fragmentation failed (%s), using fallback queries", exc)

    return _fallback_queries(idea)


# ---------------------------------------------------------------------------
# AI-powered fragmentation  (primary)
# ---------------------------------------------------------------------------


def _fragment_with_ai(idea: str) -> List[str]:
    """
    Ask Claude Haiku to generate complementary search queries for an idea.

    The prompt instructs the model to cover five angles: exact concept,
    alternative phrasing, market category, failed entrants, and shutdown
    analysis.  Response is expected as a bare JSON array.

    Args:
        idea: Raw startup idea string.

    Returns:
        List of query strings (up to 6).

    Raises:
        anthropic.APIError: On network / auth failures.
        json.JSONDecodeError: If the response is not parseable JSON.
    """
    prompt = (
        f'A founder wants to validate this startup idea: "{idea}"\n\n'
        "Generate 5 distinct web search queries that together cover:\n"
        "  1. The exact core concept (direct competitors / similar apps)\n"
        "  2. An alternative phrasing or synonym for the same idea\n"
        "  3. The broader market or industry category this idea belongs to\n"
        "  4. Failed or unsuccessful startups that tried something similar\n"
        "  5. Companies that shut down in this space and why\n\n"
        "Rules:\n"
        "  - Each query should be a realistic web search string (not a sentence)\n"
        "  - Queries must be meaningfully different from each other\n"
        "  - Do NOT include the founder's original phrasing verbatim in every query\n"
        "  - Return ONLY a valid JSON array of 5 strings, no markdown, no explanation\n\n"
        'Output: ["query1", "query2", "query3", "query4", "query5"]'
    )

    client = anthropic.Anthropic(api_key=CLAUDE_KEY)
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=256,
        messages=[{"role": "user", "content": prompt}],
    )

    raw: str = response.content[0].text.strip()
    logger.debug("Fragmenter raw response: %s", raw[:200])

    match = re.search(r"\[.*?\]", raw, re.DOTALL)
    if not match:
        logger.warning("Fragmenter response had no JSON array: %s", raw[:100])
        return []

    parsed = json.loads(match.group())

    if not isinstance(parsed, list):
        return []

    # Keep only non-empty strings, deduplicate while preserving order, cap at 6
    seen: set = set()
    queries: List[str] = []
    for item in parsed:
        q = str(item).strip()
        if q and q.lower() not in seen:
            seen.add(q.lower())
            queries.append(q)
        if len(queries) >= 6:
            break

    return queries


# ---------------------------------------------------------------------------
# Fallback query builder
# ---------------------------------------------------------------------------


def _fallback_queries(idea: str) -> List[str]:
    """
    Build two hard-coded search queries from the idea string.

    Used when the Claude API is unavailable or returns an unusable response.

    Args:
        idea: Raw startup idea string.

    Returns:
        List of two generic query strings.
    """
    logger.info("Using fallback query templates for idea fragmentation")
    return [
        f"startups companies similar to {idea} competitors market",
        f"failed startup {idea} shut down reasons lessons",
    ]
