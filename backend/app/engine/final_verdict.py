"""
Final verdict module.

Uses Claude Sonnet to synthesise all pipeline outputs into a single
holistic verdict: pursue / test / do_not_pursue.

The LTV:CAC ratio, when available, acts as an explicit gate:
  - ratio >= 3:1  -> strong PURSUE signal (high confidence floor)
  - ratio 1.5-3:1 -> lean TEST unless other metrics are exceptional
  - ratio < 1.5:1 -> strong DO NOT PURSUE signal unless market is huge

Returns None if CLAUDE_KEY is missing or the API call fails.
"""

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from ..config import CLAUDE_KEY
from ..utils.claude_client import call_claude
from ..models.schema import (
    FinalVerdict,
    MarketMetrics,
    PsychometricAnalysis,
    SWOTAnalysis,
    UnitEconomicsAssessment,
)
from ..utils.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# LTV:CAC gate — evaluated BEFORE calling Claude
# ---------------------------------------------------------------------------

def _ltv_cac_gate(
    unit_economics: Optional[UnitEconomicsAssessment],
) -> Tuple[str, str]:
    """
    Derive a directional signal and label from the LTV:CAC ratio.

    Returns:
        (signal, label) where signal is "pursue" | "test" | "avoid" | "unknown"
        and label is a human-readable string for the Claude prompt.
    """
    if not unit_economics or unit_economics.ratio is None:
        return "unknown", "LTV:CAC ratio not provided — cannot factor into gate."

    ratio = unit_economics.ratio

    if ratio >= 3.0:
        return (
            "pursue",
            f"LTV:CAC = {ratio:.1f}:1 — EXCEEDS 3:1 benchmark. "
            "Unit economics are healthy; lean strongly toward PURSUE.",
        )
    elif ratio >= 1.5:
        return (
            "test",
            f"LTV:CAC = {ratio:.1f}:1 — Below 3:1 benchmark but above 1.5:1. "
            "Unit economics are marginal; lean toward TEST unless metrics are exceptional.",
        )
    else:
        return (
            "avoid",
            f"LTV:CAC = {ratio:.1f}:1 — BELOW 1.5:1. "
            "Unit economics are unsustainable; lean strongly toward DO NOT PURSUE "
            "unless market opportunity is massive and ratio can be improved.",
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def compute_final_verdict(
    idea: str,
    scores: Dict[str, int],
    unit_economics: Optional[UnitEconomicsAssessment],
    psychometric: Optional[PsychometricAnalysis],
    swot: SWOTAnalysis,
    market_metrics: MarketMetrics,
    competitor_profiles: Optional[List] = None,
    summary: str = "",
) -> Optional[FinalVerdict]:
    """
    Call Claude Sonnet to produce a holistic pursue/test/do_not_pursue verdict.

    The LTV:CAC ratio acts as a hard gate that Claude must explicitly
    address in its reasoning before arriving at a final verdict.

    Args:
        idea:           The original startup idea string.
        scores:         Dict with 5 metric keys.
        unit_economics: UnitEconomicsAssessment or None.
        psychometric:   PsychometricAnalysis or None.
        swot:           SWOTAnalysis instance.
        market_metrics: MarketMetrics instance.

    Returns:
        FinalVerdict instance, or None if Claude is unavailable.
    """
    if not CLAUDE_KEY:
        logger.warning("CLAUDE_KEY not set -- skipping final verdict")
        return None

    try:
        raw_json = _call_claude(
            idea, scores, unit_economics, psychometric, swot, market_metrics,
            competitor_profiles=competitor_profiles,
            summary=summary,
        )
        return _parse_verdict(raw_json)
    except Exception as exc:
        logger.warning("Final verdict Claude call failed: %s -- continuing", exc)
        return None


# ---------------------------------------------------------------------------
# Claude call
# ---------------------------------------------------------------------------


def _call_claude(
    idea: str,
    scores: Dict[str, int],
    unit_economics: Optional[UnitEconomicsAssessment],
    psychometric: Optional[PsychometricAnalysis],
    swot: SWOTAnalysis,
    market_metrics: MarketMetrics,
    competitor_profiles: Optional[List] = None,
    summary: str = "",
) -> Dict[str, Any]:
    """Build prompt with explicit LTV:CAC gate, call Claude Haiku, return parsed JSON."""

    # --- LTV:CAC gate ---
    ltv_cac_signal, ltv_cac_label = _ltv_cac_gate(unit_economics)

    # --- Psychometric summary ---
    if psychometric:
        psych_text = (
            f"Founder fit score: {psychometric.founder_fit_score:.0f}/100 | "
            f"Archetype: {psychometric.personality_archetype} | "
            f"Risk tolerance: {psychometric.risk_tolerance}\n"
            f"Key strengths: {', '.join(psychometric.key_strengths[:3])}\n"
            f"Key risks: {', '.join(psychometric.key_risks[:3])}"
        )
    else:
        psych_text = "Founder psychometric: not available"

    # --- SWOT (first 2 per quadrant) ---
    def fmt(items: List[str], n: int = 2) -> str:
        return " | ".join(items[:n]) if items else "none"

    swot_text = (
        f"Strengths:     {fmt(swot.strengths)}\n"
        f"Weaknesses:    {fmt(swot.weaknesses)}\n"
        f"Opportunities: {fmt(swot.opportunities)}\n"
        f"Threats:       {fmt(swot.threats)}"
    )

    # --- Competitor intelligence summary (top 5) ---
    comp_lines = []
    if competitor_profiles:
        for cp in competitor_profiles[:5]:
            comp_lines.append(
                f"  [{cp.status.upper()}] {cp.name}: {cp.business_model or 'model unclear'} "
                f"| Key lesson: {cp.key_lesson or 'none'}"
            )
    comp_intel = "\n".join(comp_lines) if comp_lines else "No detailed profiles available."

    # --- Derive verdict bias from LTV:CAC gate ---
    gate_override = ""
    if ltv_cac_signal == "pursue":
        gate_override = (
            "IMPORTANT: The LTV:CAC gate signals PURSUE. "
            "Your verdict should be 'pursue' unless the viability score is below 30 "
            "or there is an overwhelming market or execution risk in the evidence."
        )
    elif ltv_cac_signal == "avoid":
        gate_override = (
            "IMPORTANT: The LTV:CAC gate signals DO NOT PURSUE. "
            "Your verdict should be 'do_not_pursue' unless the viability score is above 65 "
            "and the market opportunity is clearly massive enough to compensate."
        )
    elif ltv_cac_signal == "test":
        gate_override = (
            "The LTV:CAC gate signals TEST. "
            "Default to 'test' unless either viability >= 65 (lean pursue) "
            "or viability <= 35 (lean do_not_pursue)."
        )
    else:
        gate_override = (
            "LTV:CAC ratio is unknown. "
            "Use viability score and market metrics as the primary decision drivers."
        )

    prompt = f"""You are a senior startup investment analyst making a final investment decision.

Startup idea: "{idea}"

=== UNIT ECONOMICS GATE (highest weight) ===
{ltv_cac_label}
{gate_override}

=== QUANTITATIVE SCORES (0-100) ===
Uniqueness score (high=good):          {scores.get('uniqueness', 50)}
Market competitiveness (low=good):     {scores.get('market_competition', 50)}
Execution difficulty (low=good):       {scores.get('execution_difficulty', 50)}
Risk score (low=good):                 {scores.get('risk', 50)}
Startup viability (high=good):         {scores.get('viability', 50)}

=== FOUNDER PSYCHOMETRIC ===
{psych_text}

=== SWOT SUMMARY ===
{swot_text}

=== MARKET METRICS ===
Market maturity:  {market_metrics.market_maturity}
Entry barrier:    {market_metrics.barrier_to_entry}
Investor interest:{market_metrics.investor_interest}
Market size:      {market_metrics.estimated_market_size}

=== COMPETITOR INTELLIGENCE ===
{comp_intel}

=== RESEARCH SUMMARY ===
{summary[:800] if summary else "No summary available."}

=== YOUR TASK ===
Synthesize ALL inputs above into a single verdict.
The LTV:CAC gate carries the MOST weight in your decision.
The viability score carries the SECOND most weight.
The other scores and qualitative signals round out the picture.

Return ONLY valid JSON (no markdown, no preamble):

{{
  "verdict": "pursue|test|do_not_pursue",
  "confidence": "high|medium|low",
  "reasoning": "2-3 sentences: start with the LTV:CAC signal, then reference viability and 1-2 other key factors",
  "key_factors": ["LTV:CAC assessment", "viability / market factor", "risk or differentiation factor"]
}}

Verdict criteria (in priority order):
1. LTV:CAC gate: ratio >= 3 -> lean pursue; 1.5-3 -> lean test; < 1.5 -> lean do_not_pursue
2. Viability: >= 65 -> pursue; 40-64 -> test; < 40 -> do_not_pursue
3. Risk: > 75 is a strong negative signal regardless of other factors
4. Uniqueness: < 20 in a high-competition market is a strong negative signal
5. Set confidence=high only if LTV:CAC gate and viability agree on the same verdict
"""

    logger.info("Calling Claude Haiku for final verdict (LTV:CAC gate: %s)", ltv_cac_signal)
    raw: str = call_claude(prompt, max_tokens=512)
    logger.debug("Final verdict raw response: %d chars", len(raw))

    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON in final verdict response: {raw[:200]}")

    return json.loads(match.group())


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------


def _parse_verdict(data: Dict[str, Any]) -> Optional[FinalVerdict]:
    """
    Convert raw JSON dict to FinalVerdict with validation.

    Args:
        data: Parsed JSON from Claude.

    Returns:
        FinalVerdict instance or None on parsing error.
    """
    try:
        verdict_raw = str(data.get("verdict", "test")).lower()
        verdict = verdict_raw if verdict_raw in {"pursue", "test", "do_not_pursue"} else "test"

        confidence_raw = str(data.get("confidence", "medium")).lower()
        confidence = confidence_raw if confidence_raw in {"high", "medium", "low"} else "medium"

        def ensure_str_list(val) -> list:
            if not isinstance(val, list):
                return []
            return [str(item).strip() for item in val if str(item).strip()]

        reasoning = str(data.get("reasoning", "")).strip()
        if not reasoning:
            reasoning = "Holistic assessment based on market metrics and unit economics."

        logger.info("Final verdict: %s (confidence=%s)", verdict, confidence)

        return FinalVerdict(
            verdict=verdict,
            confidence=confidence,
            reasoning=reasoning,
            key_factors=ensure_str_list(data.get("key_factors", [])),
        )

    except Exception as exc:
        logger.warning("Failed to parse final verdict: %s", exc)
        return None
