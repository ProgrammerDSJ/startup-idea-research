"""
Scoring module: computes five quantitative validation metrics for a startup idea.

All inputs come from the metric_inputs dict returned by Claude deep_research,
plus founder_fit_score from psychometric analysis (defaults to 50 if unavailable).

Metric formulas:
  1. Uniqueness           = clamp(100 * (1 - weighted_sim))
  2. Market Competition   = clamp(100 * weighted_comp)
  3. Execution Difficulty = clamp(100 * weighted_exec)
  4. Risk Score           = clamp(100 * weighted_risk)
  5. Startup Viability    = clamp(composite of all 4 + founder_fit_score)
"""

from typing import Dict

from ..utils.logger import get_logger
from ..utils.math_utils import clamp_score

logger = get_logger(__name__)

# Default sub-factor value when Claude does not return it
_DEFAULT = 0.5


# ---------------------------------------------------------------------------
# Metric 1 — Uniqueness
# ---------------------------------------------------------------------------


def compute_uniqueness(
    semantic_similarity: float,
    feature_overlap: float,
    problem_overlap: float,
) -> int:
    """
    Compute how unique the idea is relative to existing competitors.

    Formula: clamp(100 * (1 - (0.5*sem_sim + 0.3*feat_overlap + 0.2*prob_overlap)))

    Args:
        semantic_similarity: 0-1 overall conceptual similarity to competitors.
        feature_overlap:     0-1 overlap in product features.
        problem_overlap:     0-1 overlap in problem statement.

    Returns:
        Integer uniqueness score in [0, 100]. High = more unique.
    """
    weighted_sim = (
        0.5 * semantic_similarity
        + 0.3 * feature_overlap
        + 0.2 * problem_overlap
    )
    score = clamp_score(100.0 * (1.0 - weighted_sim))
    logger.debug("Uniqueness: weighted_sim=%.3f -> %d", weighted_sim, score)
    return score


# ---------------------------------------------------------------------------
# Metric 2 — Market Competition
# ---------------------------------------------------------------------------


def compute_market_competition(
    competitor_density: float,
    funding_strength: float,
    brand_strength: float,
) -> int:
    """
    Compute how competitive the target market is.

    Formula: clamp(100 * (0.4*density + 0.3*funding + 0.3*brand))

    Args:
        competitor_density: 0-1 (len(competitors) / 20).
        funding_strength:   0-1 strength of competitor funding.
        brand_strength:     0-1 incumbent brand dominance.

    Returns:
        Integer score in [0, 100]. Low = less competitive (good for entry).
    """
    weighted = (
        0.4 * competitor_density
        + 0.3 * funding_strength
        + 0.3 * brand_strength
    )
    score = clamp_score(100.0 * weighted)
    logger.debug("MarketCompetition: weighted=%.3f -> %d", weighted, score)
    return score


# ---------------------------------------------------------------------------
# Metric 3 — Execution Difficulty
# ---------------------------------------------------------------------------


def compute_execution_difficulty(
    tech_complexity: float,
    integration_count: float,
    regulatory_barrier: float,
    scalability_requirement: float,
) -> int:
    """
    Compute how hard it will be to build and scale this product.

    Formula: clamp(100 * (0.35*tech + 0.25*integ + 0.20*reg + 0.20*scale))

    Args:
        tech_complexity:         0-1 technical difficulty of building the product.
        integration_count:       0-1 normalised count of required third-party integrations.
        regulatory_barrier:      0-1 regulatory / compliance complexity.
        scalability_requirement: 0-1 infrastructure scaling demands.

    Returns:
        Integer score in [0, 100]. Low = easier to execute (good).
    """
    weighted = (
        0.35 * tech_complexity
        + 0.25 * integration_count
        + 0.20 * regulatory_barrier
        + 0.20 * scalability_requirement
    )
    score = clamp_score(100.0 * weighted)
    logger.debug("ExecutionDifficulty: weighted=%.3f -> %d", weighted, score)
    return score


# ---------------------------------------------------------------------------
# Metric 4 — Risk Score
# ---------------------------------------------------------------------------


def compute_risk(
    market_risk: float,
    execution_risk: float,
    financial_risk: float,
    adoption_risk: float,
    competition_risk: float,
) -> int:
    """
    Compute the overall startup risk score.

    Formula: clamp(100 * (0.25*mkt + 0.25*exec + 0.20*fin + 0.15*adopt + 0.15*comp))

    Args:
        market_risk:      0-1 uncertainty about market existence / timing.
        execution_risk:   0-1 probability of failing to build the product.
        financial_risk:   0-1 capital requirements and runway risk.
        adoption_risk:    0-1 difficulty of getting initial user adoption.
        competition_risk: 0-1 risk of being out-competed.

    Returns:
        Integer score in [0, 100]. Low = lower risk (good).
    """
    weighted = (
        0.25 * market_risk
        + 0.25 * execution_risk
        + 0.20 * financial_risk
        + 0.15 * adoption_risk
        + 0.15 * competition_risk
    )
    score = clamp_score(100.0 * weighted)
    logger.debug("Risk: weighted=%.3f -> %d", weighted, score)
    return score


# ---------------------------------------------------------------------------
# Metric 5 — Startup Viability
# ---------------------------------------------------------------------------


def compute_viability(
    risk: int,
    uniqueness: int,
    market_competition: int,
    market_size_score: float,
    founder_fit_score: float,
) -> int:
    """
    Compute overall startup viability from the four upstream metrics.

    Formula:
        clamp(0.30*(100-risk) + 0.25*uniqueness + 0.20*(100-competition)
              + 0.15*market_size_score + 0.10*founder_fit_score)

    Args:
        risk:               Risk score from compute_risk() [0-100].
        uniqueness:         Uniqueness score from compute_uniqueness() [0-100].
        market_competition: Competition score from compute_market_competition() [0-100].
        market_size_score:  Market size score returned by Claude [0-100].
        founder_fit_score:  Founder-market fit from psychometric analysis [0-100].

    Returns:
        Integer viability score in [0, 100]. High = more viable.
    """
    raw = (
        0.30 * (100.0 - risk)
        + 0.25 * uniqueness
        + 0.20 * (100.0 - market_competition)
        + 0.15 * market_size_score
        + 0.10 * founder_fit_score
    )
    score = clamp_score(raw)
    logger.debug(
        "Viability: risk=%d uniqueness=%d comp=%d mkt_size=%.1f fit=%.1f -> %d",
        risk, uniqueness, market_competition, market_size_score, founder_fit_score, score,
    )
    return score


# ---------------------------------------------------------------------------
# Master scorer
# ---------------------------------------------------------------------------


def compute_all_scores(
    metric_inputs: Dict[str, float],
    founder_fit_score: float = 50.0,
) -> Dict[str, int]:
    """
    Compute all 5 validation scores from Claude's metric_inputs dict.

    Args:
        metric_inputs:     Dict of normalised sub-factors returned by deep_research.
                           Missing keys default to 0.5 (except market_size_score -> 50.0).
        founder_fit_score: Psychometric founder-market fit score [0-100].
                           Defaults to 50 if psychometric analysis unavailable.

    Returns:
        Dict with keys: uniqueness, market_competition, execution_difficulty,
        risk, viability — each an int in [0, 100].
    """
    def _f(key: str, default: float = _DEFAULT) -> float:
        """Extract a float sub-factor with a safe default."""
        val = metric_inputs.get(key, default)
        try:
            return float(val)
        except (TypeError, ValueError):
            return default

    uniqueness = compute_uniqueness(
        semantic_similarity=_f("semantic_similarity"),
        feature_overlap=_f("feature_overlap"),
        problem_overlap=_f("problem_overlap"),
    )

    market_competition = compute_market_competition(
        competitor_density=_f("competitor_density"),
        funding_strength=_f("funding_strength"),
        brand_strength=_f("brand_strength"),
    )

    execution_difficulty = compute_execution_difficulty(
        tech_complexity=_f("tech_complexity"),
        integration_count=_f("integration_count_norm"),
        regulatory_barrier=_f("regulatory_barrier"),
        scalability_requirement=_f("scalability_requirement"),
    )

    risk = compute_risk(
        market_risk=_f("market_risk"),
        execution_risk=_f("execution_risk"),
        financial_risk=_f("financial_risk"),
        adoption_risk=_f("adoption_risk"),
        competition_risk=_f("competition_risk"),
    )

    market_size_score = _f("market_size_score", 50.0)

    viability = compute_viability(
        risk=risk,
        uniqueness=uniqueness,
        market_competition=market_competition,
        market_size_score=market_size_score,
        founder_fit_score=founder_fit_score,
    )

    scores: Dict[str, int] = {
        "uniqueness": uniqueness,
        "market_competition": market_competition,
        "execution_difficulty": execution_difficulty,
        "risk": risk,
        "viability": viability,
    }

    logger.info(
        "Scores -- uniqueness: %d | competition: %d | execution: %d | risk: %d | viability: %d",
        uniqueness, market_competition, execution_difficulty, risk, viability,
    )
    return scores
