"""
Deep research module: synthesises all gathered web research into structured
competitive intelligence using Claude Sonnet.

This is the highest-value AI call in the pipeline. It receives:
  - The original startup idea
  - All deduplicated search results (title + URL + content snippet)
  - Forum/community results (Reddit, HN, ProductHunt, Quora, Trustpilot)
  - The flat competitor list produced by the extraction module
  - Optional founder questionnaire answers

And it produces:
  - A SWOT analysis framed for a new market entrant
  - Qualitative market metrics (maturity, barrier to entry, etc.)
  - Per-competitor deep profiles (growth story, real gaps, failure reasons)
  - A comprehensive narrative summary
  - A 10x assessment (if the founder described their solution)

Critical honesty rules (enforced via prompt):
  - current_gaps must be evidence-based; empty list if none found
  - shutdown_reasons must come from research evidence; "unclear" if not found
  - The model must not fabricate any information
"""

import json
import re
from typing import Any, Dict, List, Optional

import anthropic

from ..config import CLAUDE_KEY
from ..models.schema import (
    CompetitorProfile,
    FounderInputs,
    MarketMetrics,
    SWOTAnalysis,
)
from ..utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run_deep_analysis(
    idea: str,
    search_results: List[Dict[str, Any]],
    forum_results: List[Dict[str, Any]],
    competitors: List[str],
    founder_inputs: Optional[FounderInputs] = None,
) -> Dict[str, Any]:
    """
    Run a full competitive intelligence analysis using Claude Sonnet.

    Sends a structured digest of all gathered research to Claude and parses
    the structured JSON response into typed model objects.

    Args:
        idea:           The original startup idea string.
        search_results: All deduplicated Exa results across every query.
        forum_results:  Forum/community results from fetch_forum_insights().
        competitors:    Flat list of competitor names from the extraction step.
        founder_inputs: Optional structured founder questionnaire answers.

    Returns:
        Dictionary with keys:
          - ``swot``                : SWOTAnalysis instance
          - ``market_metrics``      : MarketMetrics instance
          - ``competitor_profiles`` : List[CompetitorProfile]
          - ``summary``             : str — comprehensive narrative
          - ``ten_x_assessment``    : str — Claude's 10x comparison (empty if no solution)

    Note:
        Never raises.  On any failure the function returns a safe stub so the
        pipeline can continue and the user still receives a partial response.
    """
    if not CLAUDE_KEY:
        logger.warning("CLAUDE_KEY not set -- returning stub deep analysis")
        return _stub_analysis(idea, competitors)

    try:
        raw_json = _call_claude(idea, search_results, forum_results, competitors, founder_inputs)
        return _parse_analysis(raw_json, competitors)
    except Exception as exc:
        logger.error("Deep analysis Claude call failed: %s", exc, exc_info=True)
        return _stub_analysis(idea, competitors)


# ---------------------------------------------------------------------------
# Claude Sonnet call
# ---------------------------------------------------------------------------

_SCHEMA_DESCRIPTION = """
{
  "swot": {
    "strengths":     ["string", ...],
    "weaknesses":    ["string", ...],
    "opportunities": ["string", ...],
    "threats":       ["string", ...]
  },
  "market_metrics": {
    "market_maturity":          "emerging|growing|mature|declining",
    "barrier_to_entry":         "low|medium|high",
    "monetisation_difficulty":  "low|medium|high",
    "investor_interest":        "low|medium|high",
    "estimated_market_size":    "string (e.g. '$2.4B growing')"
  },
  "competitor_profiles": [
    {
      "name":             "string",
      "status":           "active|acquired|shutdown",
      "how_they_grew":    "string (empty string for shutdown companies)",
      "current_gaps":     ["string", ...],
      "shutdown_reasons": ["string", ...],
      "key_lesson":       "string"
    }
  ],
  "summary": "string - 3-5 sentence narrative for a founder",
  "ten_x_assessment": "string - 1-2 sentences comparing solution to incumbents, empty string if no solution was described"
}
"""


def _call_claude(
    idea: str,
    search_results: List[Dict[str, Any]],
    forum_results: List[Dict[str, Any]],
    competitors: List[str],
    founder_inputs: Optional[FounderInputs],
) -> Dict[str, Any]:
    """
    Send the full research digest to Claude Sonnet and return the parsed JSON.

    Args:
        idea:           Startup idea string.
        search_results: All deduplicated Exa results.
        forum_results:  Forum/community results tagged with source=forum.
        competitors:    Flat competitor name list.
        founder_inputs: Optional founder questionnaire answers.

    Returns:
        Parsed Python dict from Claude's JSON response.

    Raises:
        anthropic.APIError: On API / network failure.
        json.JSONDecodeError: If Claude's response cannot be parsed.
        ValueError: If Claude's response does not contain a JSON object.
    """
    digest = _build_digest(search_results)
    forum_digest = _build_forum_digest(forum_results)
    competitor_list_str = ", ".join(competitors) if competitors else "none identified"
    founder_section = _build_founder_section(founder_inputs)

    prompt = f"""You are a senior startup market intelligence analyst.
A founder has the following startup idea:
"{idea}"

I have gathered web research about this market. Below is the digest of search results,
followed by the list of identified competitor companies.

=== SEARCH RESULTS DIGEST ===
{digest}

=== FORUM / COMMUNITY INSIGHTS (Reddit, HN, ProductHunt, Quora, Trustpilot) ===
{forum_digest}

=== IDENTIFIED COMPETITORS ===
{competitor_list_str}
{founder_section}
=== YOUR TASK ===
Produce a deep competitive intelligence analysis in the exact JSON schema shown below.

=== CRITICAL RULES (follow strictly) ===
1. SWOT: Frame everything from the perspective of a NEW founder entering this market TODAY.
   Be specific -- avoid generic platitudes like "large market opportunity".

2. market_metrics: Infer qualitatively from the evidence in the search results.
   Use ONLY these exact values:
   - market_maturity: "emerging" | "growing" | "mature" | "declining"
   - barrier_to_entry: "low" | "medium" | "high"
   - monetisation_difficulty: "low" | "medium" | "high"
   - investor_interest: "low" | "medium" | "high"
   - estimated_market_size: a short text string like "$1.2B (growing)" or "unclear from data"

3. competitor_profiles: Include profiles for the most significant active competitors AND
   any companies that are known to have shut down or been acquired.
   - how_they_grew: Summarise their key growth drivers based on what the search results say.
     Leave as empty string "" for shutdown companies.
   - current_gaps: List ONLY gaps that are DIRECTLY EVIDENCED by the search result snippets
     OR the forum/community insights above.
     If no real gap is found in the evidence, return an EMPTY array [].
     DO NOT invent or assume gaps. DO NOT add gaps just to seem helpful.
   - shutdown_reasons: Only for status="shutdown" companies. List reasons found in evidence.
     If unclear, use ["Exact reasons unclear from available data"].
   - key_lesson: One concrete, actionable takeaway for the new founder.

4. summary: Write 3-5 sentences synthesising the overall landscape for the founder.
   Be direct, honest, and evidence-based. No fluff.

5. Return ONLY the JSON object. No markdown fences, no explanation, no preamble.

6. If a solution_description was provided in the FOUNDER CONTEXT above, assess whether it
   is genuinely 10x better than the incumbent solutions found in research. Be specific --
   name the comparison. Write 1-2 sentences in the "ten_x_assessment" field.
   If no solution was described, set "ten_x_assessment" to "".

7. Reference the founder's unfair_advantage (if provided) when evaluating competitive
   viability in the summary and SWOT threats/strengths sections.

=== REQUIRED JSON SCHEMA ===
{_SCHEMA_DESCRIPTION}
"""

    logger.info("Calling Claude Sonnet for deep analysis (idea: '%s')", idea[:60])
    client = anthropic.Anthropic(api_key=CLAUDE_KEY)
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )

    raw: str = response.content[0].text.strip()
    logger.debug("Deep research raw response length: %d chars", len(raw))

    # Extract the outermost JSON object from the response
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON object found in Claude response: {raw[:200]}")

    return json.loads(match.group())


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------


def _parse_analysis(
    data: Dict[str, Any],
    competitors: List[str],
) -> Dict[str, Any]:
    """
    Convert the raw Claude JSON dict into typed Pydantic-compatible dicts.

    Applies defensive defaults at every level so a partial response from
    Claude still yields a valid AnalyzeResponse.

    Args:
        data:        Raw parsed JSON dict from Claude.
        competitors: Fallback competitor list (used if profiles are missing).

    Returns:
        Dict with ``swot``, ``market_metrics``, ``competitor_profiles``,
        ``summary``, and ``ten_x_assessment``.
    """
    # --- SWOT ---
    raw_swot = data.get("swot", {})
    swot = SWOTAnalysis(
        strengths=_ensure_str_list(raw_swot.get("strengths", [])),
        weaknesses=_ensure_str_list(raw_swot.get("weaknesses", [])),
        opportunities=_ensure_str_list(raw_swot.get("opportunities", [])),
        threats=_ensure_str_list(raw_swot.get("threats", [])),
    )

    # --- Market metrics ---
    raw_mm = data.get("market_metrics", {})
    market_metrics = MarketMetrics(
        market_maturity=str(raw_mm.get("market_maturity", "unknown")),
        barrier_to_entry=str(raw_mm.get("barrier_to_entry", "unknown")),
        monetisation_difficulty=str(raw_mm.get("monetisation_difficulty", "unknown")),
        investor_interest=str(raw_mm.get("investor_interest", "unknown")),
        estimated_market_size=str(raw_mm.get("estimated_market_size", "unknown")),
    )

    # --- Competitor profiles ---
    raw_profiles = data.get("competitor_profiles", [])
    profiles: List[CompetitorProfile] = []

    if isinstance(raw_profiles, list):
        for p in raw_profiles:
            if not isinstance(p, dict) or not p.get("name"):
                continue
            status_raw = str(p.get("status", "active")).lower()
            status = status_raw if status_raw in ("active", "acquired", "shutdown") else "active"
            profiles.append(
                CompetitorProfile(
                    name=str(p.get("name", "")).strip(),
                    status=status,
                    how_they_grew=str(p.get("how_they_grew", "")),
                    current_gaps=_ensure_str_list(p.get("current_gaps", [])),
                    shutdown_reasons=_ensure_str_list(p.get("shutdown_reasons", [])),
                    key_lesson=str(p.get("key_lesson", "")),
                )
            )

    # If Claude returned no profiles, build stubs from the competitor name list
    if not profiles and competitors:
        profiles = [
            CompetitorProfile(
                name=name,
                status="active",
                how_they_grew="",
                current_gaps=[],
                shutdown_reasons=[],
                key_lesson="",
            )
            for name in competitors
        ]

    # --- Summary ---
    summary = str(data.get("summary", "")).strip()
    if not summary:
        summary = (
            f"Research surfaced {len(competitors)} competitor(s) in the "
            f"'{idea_placeholder(competitors)}' space. "
            "Conduct further due diligence before committing resources."
        )

    # --- 10x assessment ---
    ten_x_assessment = str(data.get("ten_x_assessment", "")).strip()

    logger.info(
        "Deep analysis parsed: %d SWOT items | %d profiles | summary %d chars",
        len(swot.strengths) + len(swot.weaknesses) + len(swot.opportunities) + len(swot.threats),
        len(profiles),
        len(summary),
    )

    return {
        "swot": swot,
        "market_metrics": market_metrics,
        "competitor_profiles": profiles,
        "summary": summary,
        "ten_x_assessment": ten_x_assessment,
    }


# ---------------------------------------------------------------------------
# Stub fallback (no Claude key or API failure)
# ---------------------------------------------------------------------------


def _stub_analysis(idea: str, competitors: List[str]) -> Dict[str, Any]:
    """
    Return a minimal but valid analysis dict when Claude is unavailable.

    Args:
        idea:        Startup idea string (used only for logging here).
        competitors: Flat competitor name list.

    Returns:
        Dict with typed Pydantic model instances and a basic summary.
    """
    logger.warning("Returning stub deep analysis (Claude unavailable)")

    stub_profiles = [
        CompetitorProfile(
            name=name,
            status="active",
            how_they_grew="Data unavailable (Claude API not configured).",
            current_gaps=[],
            shutdown_reasons=[],
            key_lesson="Enable CLAUDE_API_KEY for full competitor profiling.",
        )
        for name in competitors
    ]

    return {
        "swot": SWOTAnalysis(),
        "market_metrics": MarketMetrics(),
        "competitor_profiles": stub_profiles,
        "summary": (
            f"Deep analysis is unavailable because the Claude API key is not configured. "
            f"Identified {len(competitors)} competitor(s): {', '.join(competitors[:5])}. "
            f"Add CLAUDE_API_KEY to backend/.env for full SWOT and competitor profiling."
        ),
        "ten_x_assessment": "",
    }


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _build_digest(search_results: List[Dict[str, Any]]) -> str:
    """
    Format all search results into a rich plain-text digest for the Claude prompt.

    Exa results include highlights, summaries, and full page text which are
    already assembled into the ``content`` field by the research module.
    We pass up to 1 500 characters per result giving Claude far more signal.

    Args:
        search_results: List of normalised Exa result dicts.

    Returns:
        Multi-line string digest ready for embedding in the analysis prompt.
    """
    if not search_results:
        return "(no search results)"

    lines: List[str] = []
    for idx, r in enumerate(search_results[:40], start=1):
        title = r.get("title", "").strip()
        url = r.get("url", "").strip()
        pub_date = r.get("published_date", "").strip()
        content = r.get("content", "").strip()[:1500]
        date_str = f"  Published: {pub_date}\n" if pub_date else ""
        lines.append(
            f"[{idx}]\n"
            f"  Title    : {title}\n"
            f"  URL      : {url}\n"
            f"{date_str}"
            f"  Content  :\n{content}"
        )
    return "\n\n".join(lines)


def _build_forum_digest(forum_results: List[Dict[str, Any]]) -> str:
    """
    Format forum/community results into a labelled plain-text digest.

    Uses the same format as _build_digest but labels the source clearly
    so Claude can distinguish community complaints from general market info.

    Args:
        forum_results: Normalised Exa result dicts with source="forum".

    Returns:
        Multi-line string digest for the forum section of the prompt.
    """
    if not forum_results:
        return "(no forum results found)"

    lines: List[str] = []
    for idx, r in enumerate(forum_results[:20], start=1):
        title = r.get("title", "").strip()
        url = r.get("url", "").strip()
        pub_date = r.get("published_date", "").strip()
        content = r.get("content", "").strip()[:1000]
        date_str = f"  Published: {pub_date}\n" if pub_date else ""
        lines.append(
            f"[F{idx}]\n"
            f"  Title    : {title}\n"
            f"  URL      : {url}\n"
            f"{date_str}"
            f"  Content  :\n{content}"
        )
    return "\n\n".join(lines)


def _build_founder_section(founder_inputs: Optional[FounderInputs]) -> str:
    """
    Build the FOUNDER CONTEXT block for the Claude prompt.

    Returns an empty string if no founder inputs were provided, so the
    prompt is unchanged for API callers that omit the questionnaire.

    Args:
        founder_inputs: FounderInputs instance or None.

    Returns:
        Formatted string section (with leading newline) or empty string.
    """
    if not founder_inputs:
        return ""

    fi = founder_inputs

    lines = ["\n=== FOUNDER CONTEXT ==="]

    if fi.problem_validation:
        lines.append(f"Problem validation  : {fi.problem_validation}")

    if fi.solution_description:
        lines.append(f"Proposed solution   : {fi.solution_description}")

    if fi.unfair_advantage:
        lines.append(f"Unfair advantage    : {fi.unfair_advantage}")

    if fi.potential_customers is not None:
        lines.append(f"Estimated customers : {fi.potential_customers:,}")

    if fi.willingness_to_pay is not None:
        wtp_str = f"${fi.willingness_to_pay:,.2f}/yr"
        if fi.tam is not None:
            wtp_str += f"  -> TAM ~${fi.tam:,.0f}"
        lines.append(f"Willingness to pay  : {wtp_str}")

    if fi.ltv is not None or fi.cac is not None:
        ltv_str = f"${fi.ltv}" if fi.ltv is not None else "unknown"
        cac_str = f"${fi.cac}" if fi.cac is not None else "unknown"
        lines.append(f"LTV / CAC           : {ltv_str} / {cac_str}")

    lines.append("")  # trailing blank line before TASK section
    return "\n".join(lines) + "\n"


def _ensure_str_list(value: Any) -> List[str]:
    """
    Coerce a value to a list of non-empty strings.

    Handles None, non-list, and mixed-type list inputs defensively.

    Args:
        value: Raw value from Claude's JSON response.

    Returns:
        List of cleaned string items.
    """
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def idea_placeholder(competitors: List[str]) -> str:
    """Return a short label using the first competitor name, for summary fallback."""
    return competitors[0] if competitors else "this"
