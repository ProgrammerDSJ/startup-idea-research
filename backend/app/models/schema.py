"""
Pydantic request and response schemas for the Startup Idea Validator API.

Phase-2 schemas add deep competitive intelligence:
  - SWOTAnalysis            — strengths, weaknesses, opportunities, threats
  - MarketMetrics           — qualitative market characteristics
  - CompetitorProfile       — per-company deep profile (active winners + failed players)
  - FounderInputs           — structured founder questionnaire answers
  - UnitEconomicsAssessment — LTV:CAC viability verdict
  - PsychometricAnalysis    — Claude founder psychometric profile
  - FinalVerdict            — Claude holistic pursue/test/do_not_pursue verdict
  - AnalyzeResponse         — full enriched response
"""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Founder questionnaire
# ---------------------------------------------------------------------------


class FounderInputs(BaseModel):
    """
    Structured answers from the founder questionnaire.

    All fields are optional so callers can supply only what they know.
    The pipeline uses whatever is provided to personalise the AI analysis.
    """

    problem_validation: str = Field(
        default="",
        description="How people currently struggle with the problem (Q1).",
    )
    potential_customers: Optional[int] = Field(
        default=None,
        description="Estimated number of addressable customers (Q2a).",
    )
    willingness_to_pay: Optional[float] = Field(
        default=None,
        description="Estimated annual willingness to pay per customer in USD (Q2b).",
    )
    tam: Optional[float] = Field(
        default=None,
        description="Computed Total Addressable Market: customers x willingness_to_pay.",
    )
    solution_description: str = Field(
        default="",
        description="Founder's proposed solution and how it beats existing alternatives (Q3).",
    )
    unfair_advantage: str = Field(
        default="",
        description="Founder's secret or unfair advantage in this space (Q4).",
    )
    ltv: Optional[float] = Field(
        default=None,
        description="Estimated customer Lifetime Value in USD (Q5a).",
    )
    cac: Optional[float] = Field(
        default=None,
        description="Estimated Customer Acquisition Cost in USD (Q5b).",
    )


# ---------------------------------------------------------------------------
# Unit economics verdict
# ---------------------------------------------------------------------------


class UnitEconomicsAssessment(BaseModel):
    """
    LTV:CAC viability verdict derived from founder-provided unit economics.

    Attributes:
        status: pursue (>=3:1), do_not_pursue (<3:1), or test (unknown).
        ratio:  LTV / CAC, None if either value was not provided.
        reason: Short human-readable explanation of the verdict.
    """

    status: Literal["pursue", "do_not_pursue", "test"] = Field(
        ...,
        description="Viability verdict based on LTV:CAC ratio.",
    )
    ratio: Optional[float] = Field(
        default=None,
        description="LTV divided by CAC. None if either value was not provided.",
    )
    reason: str = Field(
        ...,
        description="Short explanation of the verdict.",
    )


# ---------------------------------------------------------------------------
# Psychometric analysis (Llama 3.3 70B via Groq)
# ---------------------------------------------------------------------------


class PsychometricAnalysis(BaseModel):
    """
    Founder psychometric profile produced by Claude.

    Attributes:
        personality_archetype: Primary founder archetype.
        risk_tolerance:        Founder's risk appetite.
        execution_capability:  Qualitative narrative on execution ability.
        market_intuition:      Qualitative narrative on market understanding.
        founder_market_fit:    Qualitative narrative on founder-market alignment.
        founder_fit_score:     Numeric score 0-100 feeding Viability metric.
        key_strengths:         List of identified founder strengths.
        key_risks:             List of identified founder risks.
        raw_analysis:          Full Claude narrative shown in the UI.
    """

    personality_archetype: Literal["visionary", "executor", "analyst", "connector"] = Field(
        ...,
        description="Primary founder personality archetype.",
    )
    risk_tolerance: Literal["low", "medium", "high"] = Field(
        ...,
        description="Founder's risk appetite.",
    )
    execution_capability: str = Field(
        default="",
        description="Qualitative narrative about execution ability.",
    )
    market_intuition: str = Field(
        default="",
        description="Qualitative narrative about market understanding.",
    )
    founder_market_fit: str = Field(
        default="",
        description="Qualitative narrative about founder-market alignment.",
    )
    founder_fit_score: float = Field(
        ...,
        ge=0,
        le=100,
        description="Numeric founder-market fit score (0-100).",
    )
    key_strengths: List[str] = Field(
        default_factory=list,
        description="Identified founder strengths.",
    )
    key_risks: List[str] = Field(
        default_factory=list,
        description="Identified founder risks.",
    )
    raw_analysis: str = Field(
        default="",
        description="Full Llama psychometric narrative.",
    )


# ---------------------------------------------------------------------------
# Final verdict (Claude Sonnet holistic synthesis)
# ---------------------------------------------------------------------------


class FinalVerdict(BaseModel):
    """
    Holistic pursue/test/do_not_pursue verdict from Claude Sonnet.

    Attributes:
        verdict:      The binary recommendation.
        confidence:   Model confidence in the verdict.
        reasoning:    2-3 sentence holistic explanation.
        key_factors:  Bullet points driving the decision.
    """

    verdict: Literal["pursue", "test", "do_not_pursue"] = Field(
        ...,
        description="Holistic investment verdict.",
    )
    confidence: Literal["high", "medium", "low"] = Field(
        ...,
        description="Confidence level in the verdict.",
    )
    reasoning: str = Field(
        ...,
        description="2-3 sentence holistic explanation of the verdict.",
    )
    key_factors: List[str] = Field(
        default_factory=list,
        description="Key factors driving the verdict.",
    )


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------


class AnalyzeRequest(BaseModel):
    """
    Incoming request body for the POST /analyze endpoint.

    Attributes:
        idea:           The startup idea text to be validated.
        founder_inputs: Optional structured questionnaire answers.
    """

    idea: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="The startup idea to analyze.",
        examples=["An AI-powered grocery delivery service for rural areas"],
    )
    founder_inputs: Optional[FounderInputs] = Field(
        default=None,
        description="Optional founder questionnaire answers to personalise the analysis.",
    )


# ---------------------------------------------------------------------------
# Nested response components
# ---------------------------------------------------------------------------


class SWOTAnalysis(BaseModel):
    """
    SWOT analysis framed from the perspective of a new entrant into this market.

    All lists contain plain-English bullet strings.  Lists may be empty if
    the research did not surface enough evidence.
    """

    strengths: List[str] = Field(
        default_factory=list,
        description="Internal advantages the idea has if executed well.",
    )
    weaknesses: List[str] = Field(
        default_factory=list,
        description="Internal limitations or challenges the idea faces.",
    )
    opportunities: List[str] = Field(
        default_factory=list,
        description="External market trends or gaps the idea can exploit.",
    )
    threats: List[str] = Field(
        default_factory=list,
        description="External risks — incumbents, regulations, market shifts.",
    )


class MarketMetrics(BaseModel):
    """
    Qualitative market characteristics derived from competitive intelligence.

    All values are qualitative labels, not numeric scores, so they remain
    interpretable without domain knowledge.
    """

    market_maturity: str = Field(
        default="unknown",
        description="Overall maturity of the market space.",
        examples=["emerging", "growing", "mature", "declining"],
    )
    barrier_to_entry: str = Field(
        default="unknown",
        description="How difficult it is for a new startup to enter.",
        examples=["low", "medium", "high"],
    )
    monetisation_difficulty: str = Field(
        default="unknown",
        description="How hard it is to build a sustainable revenue model.",
        examples=["low", "medium", "high"],
    )
    investor_interest: str = Field(
        default="unknown",
        description="Estimated VC/angel investor appetite for this space.",
        examples=["low", "medium", "high"],
    )
    estimated_market_size: str = Field(
        default="unknown",
        description="Qualitative or quantitative market size estimate.",
        examples=["$2.4B (growing)", "< $500M", "multi-billion, global"],
    )


class CompetitorProfile(BaseModel):
    """
    Deep profile for a single competitor — either an active winner or a failed player.

    Attributes:
        name:             Company / product name.
        status:           Current state of the company.
        how_they_grew:    Narrative of key growth drivers (active/acquired only).
        current_gaps:     Verified, evidence-based gaps in their offering.
                          EMPTY LIST if none are found — no fabrication allowed.
        shutdown_reasons: Identified causes of failure (shutdown only).
                          Set to ["reasons unclear from available data"] if unknown.
        key_lesson:       One-line takeaway for the founder considering this space.
    """

    name: str = Field(..., description="Company or product name.")
    status: Literal["active", "acquired", "shutdown"] = Field(
        ..., description="Current company status."
    )
    how_they_grew: str = Field(
        default="",
        description="Key growth narrative (populated for active/acquired companies).",
    )
    business_model: str = Field(
        default="",
        description=(
            "Revenue model and monetization strategy. For active companies: how they make money "
            "(pricing, subscriptions, ads, marketplace cut, etc.) and any known unit economics signals. "
            "For shutdown companies: how they lost money or failed to monetize."
        ),
    )
    current_gaps: List[str] = Field(
        default_factory=list,
        description=(
            "Real, evidenced gaps in this competitor's product or strategy. "
            "Empty list if no genuine gap was found in research."
        ),
    )
    shutdown_reasons: List[str] = Field(
        default_factory=list,
        description="Identified reasons this company shut down (shutdown companies only).",
    )
    key_lesson: str = Field(
        default="",
        description="One-line strategic takeaway for a new founder.",
    )


# ---------------------------------------------------------------------------
# Top-level response
# ---------------------------------------------------------------------------


class AnalyzeResponse(BaseModel):
    """
    Full deep-intelligence analysis result returned by the validation pipeline.

    Attributes:
        idea:                  Original startup idea string.
        search_angles:         The distinct search queries that were executed.
        uniqueness:            Metric 1 — how novel the idea is (0=saturated, 100=unique).
        market_competition:    Metric 2 — market competitiveness (0=empty, 100=extreme).
        execution_difficulty:  Metric 3 — execution difficulty (0=easy, 100=very hard).
        risk:                  Metric 4 — overall risk score (0=low, 100=extreme).
        viability:             Metric 5 — startup viability (0=unviable, 100=excellent).
        swot:                  Full SWOT analysis framed for a new entrant.
        market_metrics:        Qualitative market characteristics.
        competitors:           Flat deduplicated list of competitor names.
        competitor_profiles:   Deep per-company profiles.
        summary:               Comprehensive narrative analysis.
        ten_x_assessment:      Claude's 1-2 sentence 10x comparison (empty if no solution).
        founder_inputs:        Echoed founder questionnaire answers with computed TAM.
        unit_economics:        LTV:CAC viability verdict (None if not provided).
        psychometric_analysis: Claude founder psychometric profile (None if unavailable).
        final_verdict:         Claude holistic verdict (None if unavailable).
    """

    idea: str = Field(..., description="The original startup idea.")
    search_angles: List[str] = Field(
        default_factory=list,
        description="Search queries executed during the research phase.",
    )
    uniqueness: int = Field(
        ..., ge=0, le=100,
        description="Metric 1 — Uniqueness score (0=saturated, 100=unique).",
    )
    market_competition: int = Field(
        ..., ge=0, le=100,
        description="Metric 2 — Market competitiveness (0=empty, 100=extremely competitive).",
    )
    execution_difficulty: int = Field(
        ..., ge=0, le=100,
        description="Metric 3 — Execution difficulty (0=easy, 100=very hard).",
    )
    risk: int = Field(
        ..., ge=0, le=100,
        description="Metric 4 — Overall risk score (0=low, 100=extreme).",
    )
    viability: int = Field(
        ..., ge=0, le=100,
        description="Metric 5 — Startup viability (0=unviable, 100=excellent).",
    )
    swot: SWOTAnalysis = Field(
        default_factory=SWOTAnalysis,
        description="SWOT analysis for the idea.",
    )
    market_metrics: MarketMetrics = Field(
        default_factory=MarketMetrics,
        description="Qualitative market characteristics.",
    )
    competitors: List[str] = Field(
        default_factory=list,
        description="Flat list of identified competitor names.",
    )
    competitor_profiles: List[CompetitorProfile] = Field(
        default_factory=list,
        description="Deep per-competitor intelligence profiles.",
    )
    summary: str = Field(..., description="Comprehensive narrative analysis.")
    ten_x_assessment: str = Field(
        default="",
        description="Claude's 1-2 sentence 10x comparison. Empty string if no solution described.",
    )
    founder_inputs: Optional[FounderInputs] = Field(
        default=None,
        description="Echoed founder questionnaire answers (with computed TAM if applicable).",
    )
    unit_economics: Optional[UnitEconomicsAssessment] = Field(
        default=None,
        description="LTV:CAC viability verdict. None if unit economics were not provided.",
    )
    psychometric_analysis: Optional[PsychometricAnalysis] = Field(
        default=None,
        description="Llama 3.3 70B founder psychometric profile. None if unavailable.",
    )
    final_verdict: Optional[FinalVerdict] = Field(
        default=None,
        description="Claude holistic pursue/test/do_not_pursue verdict. None if unavailable.",
    )
