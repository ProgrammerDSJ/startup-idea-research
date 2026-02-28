"""
Pipeline orchestrator for the Startup Idea Validator — Deep Intelligence Edition.

Runs the full analysis flow in seven ordered stages:

  1. Fragment      — Claude Haiku decomposes the idea into multiple search queries
  2. Multi-search  — Exa runs each query, results are merged and deduplicated
  3. Extract       — Claude Haiku (or heuristic) identifies real competitor names
  4. Forum search  — Exa targets Reddit/HN/ProductHunt/Quora for user complaints
  5. Deep analyse  — Claude Sonnet synthesises SWOT, market metrics, competitor profiles
  6. Score         — Deterministic formulas compute uniqueness / risk / competition
  7. Assemble      — Package everything into a typed AnalyzeResponse

All stage logic lives in dedicated modules; this file only orchestrates them.
"""

from typing import Any, Dict, List, Optional

from .fragmenter import fragment_idea
from .research import extract_competitors, fetch_forum_insights, multi_fetch
from .scoring import compute_all_scores
from .deep_research import run_deep_analysis
from ..models.schema import (
    AnalyzeResponse,
    FounderInputs,
    UnitEconomicsAssessment,
)
from ..utils.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Unit economics helper
# ---------------------------------------------------------------------------


def assess_unit_economics(
    founder_inputs: Optional[FounderInputs],
) -> Optional[UnitEconomicsAssessment]:
    """
    Compute a pursue / do_not_pursue / test verdict from founder unit economics.

    Rules:
      - Both LTV and CAC known:  ratio = ltv / cac
        - ratio >= 3   -> pursue
        - ratio < 3    -> do_not_pursue
      - Either unknown -> test

    Args:
        founder_inputs: FounderInputs instance or None.

    Returns:
        UnitEconomicsAssessment or None if no founder inputs were provided.
    """
    if not founder_inputs:
        return None

    ltv = founder_inputs.ltv
    cac = founder_inputs.cac

    if ltv is not None and cac is not None:
        if cac == 0:
            return UnitEconomicsAssessment(
                status="pursue",
                ratio=None,
                reason="CAC is zero -- effectively infinite LTV:CAC ratio.",
            )
        ratio = ltv / cac
        if ratio >= 3:
            return UnitEconomicsAssessment(
                status="pursue",
                ratio=round(ratio, 2),
                reason=f"LTV:CAC ratio is {ratio:.1f}:1, which meets the 3:1 threshold.",
            )
        return UnitEconomicsAssessment(
            status="do_not_pursue",
            ratio=round(ratio, 2),
            reason=(
                f"LTV:CAC ratio is {ratio:.1f}:1, below the 3:1 minimum threshold. "
                "Improve retention or reduce acquisition costs before committing."
            ),
        )

    return UnitEconomicsAssessment(
        status="test",
        ratio=None,
        reason="LTV and/or CAC not provided -- unit economics are unknown. Worth testing to validate.",
    )


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------


def run_pipeline(
    idea: str,
    founder_inputs: Optional[FounderInputs] = None,
) -> AnalyzeResponse:
    """
    Execute the complete deep startup idea validation pipeline end-to-end.

    Pipeline stages
    ---------------
    1. **Fragment**      - Claude Haiku breaks the idea into 4-6 search queries.
    2. **Multi-search**  - Each query is sent to Exa; results are deduplicated.
    3. **Extract**       - Claude Haiku (or heuristic) identifies real company names.
    4. **Forum search**  - Exa searches Reddit/HN/ProductHunt/Quora for user complaints.
    5. **Deep analyse**  - Claude Sonnet produces SWOT, market metrics, and per-
                          competitor profiles (gaps only if evidenced; failure
                          reasons only if found in research).
    6. **Score**         - Uniqueness, risk, and competition are computed from the
                          competitor count using Phase-1 formulas.
    7. **Assemble**      - All outputs are packaged into an AnalyzeResponse object.

    Args:
        idea:           The startup idea string provided by the user (via API or CLI).
        founder_inputs: Optional structured founder questionnaire answers.

    Returns:
        :class:`~app.models.schema.AnalyzeResponse` with full competitive intelligence.

    Raises:
        ValueError: If SEARCH_API_KEY is missing (raised by multi_fetch).
        Exception:  Unexpected errors from sub-modules propagate to the caller.
    """
    logger.info("-" * 60)
    logger.info("Pipeline START -- idea: '%s'", idea)
    logger.info("-" * 60)

    # Compute TAM if customers + willingness_to_pay are both provided
    if founder_inputs and founder_inputs.potential_customers and founder_inputs.willingness_to_pay:
        founder_inputs.tam = (
            founder_inputs.potential_customers * founder_inputs.willingness_to_pay
        )
        logger.info(
            "      Computed TAM: $%.0f (%d customers x $%.2f/yr)",
            founder_inputs.tam,
            founder_inputs.potential_customers,
            founder_inputs.willingness_to_pay,
        )

    # ------------------------------------------------------------------
    # Stage 1 — Fragment the idea into multiple targeted search queries
    # ------------------------------------------------------------------
    logger.info("[1/7] Fragmenting idea into search angles")
    queries: List[str] = fragment_idea(idea)
    logger.info("      Generated %d search angle(s): %s", len(queries), queries)

    # ------------------------------------------------------------------
    # Stage 2 — Run all queries through Exa and merge results
    # ------------------------------------------------------------------
    logger.info("[2/7] Running multi-angle web search (%d queries)", len(queries))
    all_results: List[Dict[str, Any]] = multi_fetch(queries, max_per_query=7)
    logger.info("      Total deduplicated results: %d", len(all_results))

    # ------------------------------------------------------------------
    # Stage 3 — Extract real competitor names from the merged results
    # ------------------------------------------------------------------
    logger.info("[3/7] Extracting competitor names (AI-powered)")
    competitors: List[str] = extract_competitors(all_results, idea)
    logger.info("      Identified %d competitor(s): %s", len(competitors), competitors)

    # ------------------------------------------------------------------
    # Stage 4 — Forum research (user complaints about competitors)
    # ------------------------------------------------------------------
    logger.info("[4/7] Fetching forum insights (Reddit, HN, ProductHunt, Quora)")
    try:
        forum_results: List[Dict[str, Any]] = fetch_forum_insights(competitors, idea)
        logger.info("      Forum results: %d", len(forum_results))
    except Exception as exc:
        logger.warning("      Forum research failed (%s) -- continuing without it", exc)
        forum_results = []

    # ------------------------------------------------------------------
    # Stage 5 — Deep competitive intelligence analysis (Claude Sonnet)
    # ------------------------------------------------------------------
    logger.info("[5/7] Running deep competitive analysis (Claude Sonnet)")
    analysis: Dict[str, Any] = run_deep_analysis(
        idea,
        all_results,
        forum_results,
        competitors,
        founder_inputs,
    )

    swot = analysis["swot"]
    market_metrics = analysis["market_metrics"]
    competitor_profiles = analysis["competitor_profiles"]
    summary = analysis["summary"]
    ten_x_assessment = analysis.get("ten_x_assessment", "")

    logger.info(
        "      SWOT: %d S / %d W / %d O / %d T | profiles: %d",
        len(swot.strengths),
        len(swot.weaknesses),
        len(swot.opportunities),
        len(swot.threats),
        len(competitor_profiles),
    )

    # ------------------------------------------------------------------
    # Stage 6 — Compute quantitative scores
    # ------------------------------------------------------------------
    logger.info("[6/7] Computing validation scores")
    scores: Dict[str, int] = compute_all_scores(competitors)

    # ------------------------------------------------------------------
    # Stage 7 — Assemble response
    # ------------------------------------------------------------------
    logger.info("[7/7] Assembling final response")
    unit_economics = assess_unit_economics(founder_inputs)

    response = AnalyzeResponse(
        idea=idea,
        search_angles=queries,
        uniqueness=scores["uniqueness"],
        risk=scores["risk"],
        competition=scores["competition"],
        swot=swot,
        market_metrics=market_metrics,
        competitors=competitors,
        competitor_profiles=competitor_profiles,
        summary=summary,
        ten_x_assessment=ten_x_assessment,
        founder_inputs=founder_inputs,
        unit_economics=unit_economics,
    )

    logger.info(
        "Pipeline COMPLETE -- uniqueness=%d risk=%d competition=%d competitors=%d",
        response.uniqueness,
        response.risk,
        response.competition,
        len(response.competitors),
    )
    logger.info("-" * 60)

    return response
