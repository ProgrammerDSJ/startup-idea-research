"""
Scoring module: computes quantitative validation metrics for a startup idea.

Phase-1 uses deterministic placeholder formulas derived from competitor count.
These functions are deliberately isolated so they can be replaced in Phase-2
with ML-based or heuristic models without touching the pipeline or API layer.

Formulas (Phase-1):
  uniqueness   = 100 − (competitors × 10)   clamped to [0, 100]
  risk         = competitors × 5             clamped to [0, 100]
  competition  = competitors × 12            clamped to [0, 100]
"""

from typing import Dict, List

from ..utils.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Individual score functions
# ---------------------------------------------------------------------------


def compute_uniqueness(competitor_count: int) -> int:
    """
    Compute how unique the idea is relative to the number of known competitors.

    A higher competitor count drives uniqueness toward zero, signalling that
    the market already has many players building something similar.

    Formula: ``max(0, min(100, 100 − competitor_count × 10))``

    Args:
        competitor_count: Number of unique competitors identified by the research module.

    Returns:
        Integer uniqueness score in the range [0, 100].
    """
    raw = 100 - (competitor_count * 10)
    score = max(0, min(100, raw))
    logger.debug("Uniqueness: raw=%d → capped=%d (n_competitors=%d)", raw, score, competitor_count)
    return score


def compute_risk(competitor_count: int) -> int:
    """
    Compute the competitive risk level for entering this market.

    More competitors increase the risk of being out-competed or underfunded
    relative to incumbents.

    Formula: ``max(0, min(100, competitor_count × 5))``

    Args:
        competitor_count: Number of unique competitors identified by the research module.

    Returns:
        Integer risk score in the range [0, 100].
    """
    raw = competitor_count * 5
    score = max(0, min(100, raw))
    logger.debug("Risk: raw=%d → capped=%d (n_competitors=%d)", raw, score, competitor_count)
    return score


def compute_competition(competitor_count: int) -> int:
    """
    Compute the saturation / competition level in the target market.

    Reflects how crowded the space already is, penalising ideas where many
    well-funded incumbents operate.

    Formula: ``max(0, min(100, competitor_count × 12))``

    Args:
        competitor_count: Number of unique competitors identified by the research module.

    Returns:
        Integer competition score in the range [0, 100].
    """
    raw = competitor_count * 12
    score = max(0, min(100, raw))
    logger.debug("Competition: raw=%d → capped=%d (n_competitors=%d)", raw, score, competitor_count)
    return score


# ---------------------------------------------------------------------------
# Composite scorer
# ---------------------------------------------------------------------------


def compute_all_scores(competitors: List[str]) -> Dict[str, int]:
    """
    Compute the full set of validation scores for a startup idea.

    Delegates to the three individual scoring functions and returns results
    as a typed dictionary consumed by the pipeline and summary generator.

    Args:
        competitors: Deduplicated list of competitor name strings.

    Returns:
        Dictionary with keys ``"uniqueness"``, ``"risk"``, and ``"competition"``,
        each mapping to an integer score in the range [0, 100].
    """
    n = len(competitors)
    logger.info("Computing scores for %d competitor(s)", n)

    scores: Dict[str, int] = {
        "uniqueness": compute_uniqueness(n),
        "risk": compute_risk(n),
        "competition": compute_competition(n),
    }

    logger.info(
        "Scores -- uniqueness: %d | risk: %d | competition: %d",
        scores["uniqueness"],
        scores["risk"],
        scores["competition"],
    )
    return scores
