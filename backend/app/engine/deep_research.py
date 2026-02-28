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

from ..config import CLAUDE_KEY
from ..utils.claude_client import call_claude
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
    psychometric_summary: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Run a full competitive intelligence analysis using Claude Sonnet.

    Sends a structured digest of all gathered research to Claude and parses
    the structured JSON response into typed model objects.

    Args:
        idea:                  The original startup idea string.
        search_results:        All deduplicated Exa results across every query.
        forum_results:         Forum/community results from fetch_forum_insights().
        competitors:           Flat list of competitor names from the extraction step.
        founder_inputs:        Optional structured founder questionnaire answers.
        psychometric_summary:  Optional psychometric narrative from Llama analysis.

    Returns:
        Dictionary with keys:
          - ``swot``                : SWOTAnalysis instance
          - ``market_metrics``      : MarketMetrics instance
          - ``competitor_profiles`` : List[CompetitorProfile]
          - ``summary``             : str — comprehensive narrative
          - ``ten_x_assessment``    : str — Claude's 10x comparison (empty if no solution)
          - ``metric_inputs``       : Dict[str, float] — raw sub-factors for scoring

    Note:
        Never raises.  On any failure the function returns a safe stub so the
        pipeline can continue and the user still receives a partial response.
    """
    if not CLAUDE_KEY:
        logger.warning("CLAUDE_KEY not set -- returning stub deep analysis")
        return _stub_analysis(idea, competitors)

    try:
        raw_json = _call_claude(
            idea, search_results, forum_results, competitors,
            founder_inputs, psychometric_summary,
        )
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
      "how_they_grew":    "string — key growth drivers, early MVP approach and product evolution if evidenced (empty string for shutdown companies)",
      "business_model":   "string — revenue model, pricing strategy, how they made or lost money",
      "current_gaps":     ["string", ...],
      "shutdown_reasons": ["string", ...],
      "key_lesson":       "string"
    }
  ],
  "summary": "string - 3-5 sentence narrative for a founder",
  "ten_x_assessment": "string - 1-2 sentences comparing solution to incumbents, empty string if no solution was described",
  "metric_inputs": {
    "semantic_similarity":      "float 0.0-1.0 - overall conceptual similarity to competitors",
    "feature_overlap":          "float 0.0-1.0 - product feature overlap with competitors",
    "problem_overlap":          "float 0.0-1.0 - overlap in problem statement",
    "competitor_density":       "float 0.0-1.0 - len(competitor list) / 20",
    "funding_strength":         "float 0.0-1.0 - strength of competitor funding",
    "brand_strength":           "float 0.0-1.0 - incumbent brand dominance",
    "tech_complexity":          "float 0.0-1.0 - technical difficulty to build",
    "integration_count_norm":   "float 0.0-1.0 - normalised count of required integrations",
    "regulatory_barrier":       "float 0.0-1.0 - regulatory and compliance complexity",
    "scalability_requirement":  "float 0.0-1.0 - infrastructure scaling demands",
    "market_risk":              "float 0.0-1.0 - market uncertainty / timing risk",
    "execution_risk":           "float 0.0-1.0 - probability of failing to build the product",
    "financial_risk":           "float 0.0-1.0 - capital requirements and runway risk",
    "adoption_risk":            "float 0.0-1.0 - difficulty of initial user adoption",
    "competition_risk":         "float 0.0-1.0 - risk of being out-competed",
    "market_size_score":        "float 0.0-100.0 - estimated market attractiveness score"
  }
}
"""


def _call_claude(
    idea: str,
    search_results: List[Dict[str, Any]],
    forum_results: List[Dict[str, Any]],
    competitors: List[str],
    founder_inputs: Optional[FounderInputs],
    psychometric_summary: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Send the full research digest to Claude Haiku and return the parsed JSON.

    Args:
        idea:                  Startup idea string.
        search_results:        All deduplicated Exa results.
        forum_results:         Forum/community results tagged with source=forum.
        competitors:           Flat competitor name list.
        founder_inputs:        Optional founder questionnaire answers.
        psychometric_summary:  Optional psychometric narrative from Llama.

    Returns:
        Parsed Python dict from Claude's JSON response.

    Raises:
        RuntimeError: On API / network failure.
        json.JSONDecodeError: If the response cannot be parsed.
        ValueError: If the response does not contain a JSON object.
    """
    digest = _build_digest(search_results)
    forum_digest = _build_forum_digest(forum_results)
    competitor_list_str = ", ".join(competitors) if competitors else "none identified"
    founder_section = _build_founder_section(founder_inputs, psychometric_summary)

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
   - business_model: Identify their revenue model and pricing strategy from what the search
     results say. For active companies: how they monetize (subscription, ads, marketplace fee,
     freemium, etc.) and any known CAC/LTV signals. For shutdown companies: how they failed to
     monetize or burned through capital. Use "unclear from data" if nothing is evidenced.
   - current_gaps: List ONLY gaps that are DIRECTLY EVIDENCED by the search result snippets
     OR the forum/community insights above.
     If no real gap is found in the evidence, return an EMPTY array [].
     DO NOT invent or assume gaps. DO NOT add gaps just to seem helpful.
   - shutdown_reasons: Only for status="shutdown" companies. List reasons found in evidence.
     If unclear, use ["Exact reasons unclear from available data"].
   - key_lesson: One concrete, actionable takeaway for the new founder.

4. summary: Write 6-8 sentences synthesising the complete picture for the founder: cover the
   industry landscape, estimated market size, market maturity, the key active competitors and
   how they grew, what business models have succeeded and failed, evidence-based gaps a new
   entrant could exploit, and a direct honest assessment of the startup's prospects.
   Be specific and evidence-based. No fluff.

5. Return ONLY the JSON object. No markdown fences, no explanation, no preamble.

6. If a solution_description was provided in the FOUNDER CONTEXT above, assess whether it
   is genuinely 10x better than the incumbent solutions found in research. Be specific --
   name the comparison. Write 1-2 sentences in the "ten_x_assessment" field.
   If no solution was described, set "ten_x_assessment" to "".

7. Reference the founder's unfair_advantage (if provided) when evaluating competitive
   viability in the summary and SWOT threats/strengths sections.

8. metric_inputs: Estimate each sub-factor as a normalized float based on all evidence.
   competitor_density = len(competitor list) / 20 (max expected).
   market_size_score ranges from 0 to 100 (not 0 to 1).
   All other values must be purely evidence-based estimates. No guessing.
   Use 0.5 as a neutral default only when evidence is completely absent for a factor.

=== REQUIRED JSON SCHEMA ===
{_SCHEMA_DESCRIPTION}
"""

    logger.info("Calling Claude Haiku for deep analysis (idea: '%s')", idea[:60])
    raw: str = call_claude(prompt, max_tokens=8192)
    logger.debug("Deep research raw response length: %d chars", len(raw))

    # First try parsing the whole response directly
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # Fall back: find first '{' and bracket-match to closing '}'
    start = raw.find("{")
    if start == -1:
        raise ValueError(f"No JSON object found in Claude response: {raw[:200]}")

    depth = 0
    for i in range(start, len(raw)):
        if raw[i] == "{":
            depth += 1
        elif raw[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(raw[start : i + 1])
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"JSON extraction failed at char {i}: {exc}. "
                        f"Response snippet: {raw[start:start+200]}"
                    ) from exc

    raise ValueError(f"No complete JSON object found in Claude response (len={len(raw)})")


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
                    business_model=str(p.get("business_model", "")),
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

    # --- metric_inputs ---
    raw_mi = data.get("metric_inputs", {})
    if not isinstance(raw_mi, dict):
        raw_mi = {}

    # Sub-factors in [0, 1]
    _UNIT_KEYS = [
        "semantic_similarity", "feature_overlap", "problem_overlap",
        "competitor_density", "funding_strength", "brand_strength",
        "tech_complexity", "integration_count_norm", "regulatory_barrier",
        "scalability_requirement", "market_risk", "execution_risk",
        "financial_risk", "adoption_risk", "competition_risk",
    ]
    metric_inputs: Dict[str, float] = {}
    for key in _UNIT_KEYS:
        try:
            val = float(raw_mi.get(key, 0.5))
            metric_inputs[key] = max(0.0, min(1.0, val))
        except (TypeError, ValueError):
            metric_inputs[key] = 0.5

    # market_size_score is 0-100
    try:
        mss = float(raw_mi.get("market_size_score", 50.0))
        metric_inputs["market_size_score"] = max(0.0, min(100.0, mss))
    except (TypeError, ValueError):
        metric_inputs["market_size_score"] = 50.0

    logger.info(
        "Deep analysis parsed: %d SWOT items | %d profiles | summary %d chars | metric_inputs OK",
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
        "metric_inputs": metric_inputs,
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
            how_they_grew="Data unavailable (deep analysis did not complete).",
            current_gaps=[],
            shutdown_reasons=[],
            key_lesson="Re-run the analysis for full competitor profiling.",
        )
        for name in competitors
    ]

    # Default metric_inputs: all at neutral 0.5 (market_size_score at 50)
    stub_metric_inputs: Dict[str, float] = {
        "semantic_similarity": 0.5, "feature_overlap": 0.5, "problem_overlap": 0.5,
        "competitor_density": min(1.0, len(competitors) / 20.0),
        "funding_strength": 0.5, "brand_strength": 0.5,
        "tech_complexity": 0.5, "integration_count_norm": 0.5,
        "regulatory_barrier": 0.5, "scalability_requirement": 0.5,
        "market_risk": 0.5, "execution_risk": 0.5, "financial_risk": 0.5,
        "adoption_risk": 0.5, "competition_risk": 0.5,
        "market_size_score": 50.0,
    }

    return {
        "swot": SWOTAnalysis(),
        "market_metrics": MarketMetrics(),
        "competitor_profiles": stub_profiles,
        "summary": (
            f"Deep analysis could not be completed (response parsing failed). "
            f"Identified {len(competitors)} competitor(s): {', '.join(competitors[:5])}. "
            f"Check backend logs for the full error. If this persists, restart the server."
        ),
        "ten_x_assessment": "",
        "metric_inputs": stub_metric_inputs,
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


def _build_founder_section(
    founder_inputs: Optional[FounderInputs],
    psychometric_summary: Optional[str] = None,
) -> str:
    """
    Build the FOUNDER CONTEXT block for the Claude prompt.

    Returns an empty string if no founder inputs were provided, so the
    prompt is unchanged for API callers that omit the questionnaire.

    Args:
        founder_inputs:       FounderInputs instance or None.
        psychometric_summary: Optional Llama psychometric narrative to include.

    Returns:
        Formatted string section (with leading newline) or empty string.
    """
    if not founder_inputs and not psychometric_summary:
        return ""

    lines = ["\n=== FOUNDER CONTEXT ==="]

    if founder_inputs:
        fi = founder_inputs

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

    if psychometric_summary:
        lines.append(f"\nFounder psychometric (Claude analysis):\n{psychometric_summary}")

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
