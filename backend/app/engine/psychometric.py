"""
Psychometric analysis module.

Uses Claude to perform a founder psychometric analysis based on the structured
questionnaire answers.

Returns a PsychometricAnalysis instance, or None if CLAUDE_KEY is not
configured or the API call fails (pipeline continues gracefully).
"""

import json
import re
from typing import Optional

from ..config import CLAUDE_KEY
from ..models.schema import FounderInputs, PsychometricAnalysis
from ..utils.claude_client import call_claude
from ..utils.logger import get_logger

logger = get_logger(__name__)

_PSYCHOMETRIC_PROMPT_TEMPLATE = """You are an expert startup coach and organizational psychologist.

A founder has answered the following questions about their startup idea:

Problem validation:
{problem_validation}

Proposed solution:
{solution_description}

Unfair advantage:
{unfair_advantage}

Estimated customers: {potential_customers}
Willingness to pay: {willingness_to_pay}
Lifetime Value (LTV): {ltv}
Customer Acquisition Cost (CAC): {cac}

Analyze the founder's psychological profile and startup readiness based on their responses.
Return your analysis ONLY as a JSON object with the following structure (no markdown, no preamble):

{{
  "personality_archetype": "visionary|executor|analyst|connector",
  "risk_tolerance": "low|medium|high",
  "execution_capability": "qualitative narrative about their ability to execute",
  "market_intuition": "qualitative narrative about their market understanding",
  "founder_market_fit": "qualitative narrative about alignment between founder and market",
  "founder_fit_score": <float 0-100>,
  "key_strengths": ["strength 1", "strength 2", "strength 3"],
  "key_risks": ["risk 1", "risk 2", "risk 3"],
  "raw_analysis": "2-3 paragraph holistic assessment of this founder"
}}

Scoring guide for founder_fit_score:
- 80-100: Exceptional clarity, strong unfair advantage, compelling unit economics
- 60-80: Solid foundation with some gaps to address
- 40-60: Early-stage thinking, needs significant validation
- 0-40: Significant founder-market misalignment detected

Be honest and evidence-based. Do not inflate scores."""


def run_psychometric_analysis(
    founder_inputs: FounderInputs,
) -> Optional[PsychometricAnalysis]:
    """
    Send founder questionnaire to Claude for psychometric analysis.

    Args:
        founder_inputs: Structured founder questionnaire answers.

    Returns:
        PsychometricAnalysis instance, or None if CLAUDE_KEY is missing
        or the API call fails.
    """
    if not CLAUDE_KEY:
        logger.warning("CLAUDE_KEY not set -- skipping psychometric analysis")
        return None

    try:
        return _call_claude(founder_inputs)
    except Exception as exc:
        logger.warning("Psychometric analysis failed: %s -- continuing", exc)
        return None


def _call_claude(founder_inputs: FounderInputs) -> Optional[PsychometricAnalysis]:
    """
    Internal: call Claude and parse the response.

    Args:
        founder_inputs: FounderInputs instance.

    Returns:
        Parsed PsychometricAnalysis or None on failure.
    """
    fi = founder_inputs
    prompt = _PSYCHOMETRIC_PROMPT_TEMPLATE.format(
        problem_validation=fi.problem_validation or "(not provided)",
        solution_description=fi.solution_description or "(not provided)",
        unfair_advantage=fi.unfair_advantage or "(not provided)",
        potential_customers=fi.potential_customers if fi.potential_customers is not None else "(not provided)",
        willingness_to_pay=f"${fi.willingness_to_pay}/yr" if fi.willingness_to_pay is not None else "(not provided)",
        ltv=f"${fi.ltv}" if fi.ltv is not None else "(not provided)",
        cac=f"${fi.cac}" if fi.cac is not None else "(not provided)",
    )

    logger.info("Calling Claude for psychometric analysis")
    raw: str = call_claude(prompt, max_tokens=1024)
    logger.debug("Psychometric raw response length: %d chars", len(raw))

    # Extract JSON object from response
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        logger.warning("No JSON found in Claude psychometric response")
        return None

    data = json.loads(match.group())
    return _parse_psychometric(data)


def _parse_psychometric(data: dict) -> Optional[PsychometricAnalysis]:
    """
    Convert raw JSON dict to PsychometricAnalysis.

    Args:
        data: Raw parsed dict from Claude.

    Returns:
        PsychometricAnalysis instance or None if required fields missing.
    """
    try:
        archetype_raw = str(data.get("personality_archetype", "analyst")).lower()
        valid_archetypes = {"visionary", "executor", "analyst", "connector"}
        archetype = archetype_raw if archetype_raw in valid_archetypes else "analyst"

        risk_raw = str(data.get("risk_tolerance", "medium")).lower()
        valid_risks = {"low", "medium", "high"}
        risk_tolerance = risk_raw if risk_raw in valid_risks else "medium"

        raw_score = data.get("founder_fit_score", 50)
        try:
            fit_score = float(raw_score)
            fit_score = max(0.0, min(100.0, fit_score))
        except (TypeError, ValueError):
            fit_score = 50.0

        def ensure_str_list(val) -> list:
            if not isinstance(val, list):
                return []
            return [str(item).strip() for item in val if str(item).strip()]

        return PsychometricAnalysis(
            personality_archetype=archetype,
            risk_tolerance=risk_tolerance,
            execution_capability=str(data.get("execution_capability", "Not assessed")).strip(),
            market_intuition=str(data.get("market_intuition", "Not assessed")).strip(),
            founder_market_fit=str(data.get("founder_market_fit", "Not assessed")).strip(),
            founder_fit_score=fit_score,
            key_strengths=ensure_str_list(data.get("key_strengths", [])),
            key_risks=ensure_str_list(data.get("key_risks", [])),
            raw_analysis=str(data.get("raw_analysis", "")).strip(),
        )

    except Exception as exc:
        logger.warning("Failed to parse psychometric response: %s", exc)
        return None
