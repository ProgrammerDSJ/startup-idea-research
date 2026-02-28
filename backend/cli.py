#!/usr/bin/env python3
"""
Command-line interface for the Startup Idea Validator — Deep Intelligence Edition.

Usage:
    python cli.py

Prompts for a startup idea, runs the founder questionnaire, then prints a rich
formatted analysis report including scores, SWOT, market metrics, founder
validation, and per-competitor deep profiles.
"""

import sys
import os

# Ensure the backend/ directory is on sys.path so `app` is importable
# when the script is executed directly (not as a package).
_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from app.engine.pipeline import run_pipeline  # noqa: E402
from app.models.schema import (  # noqa: E402
    AnalyzeResponse,
    CompetitorProfile,
    FounderInputs,
)
from app.utils.logger import get_logger  # noqa: E402

logger = get_logger(__name__)

# Column width for wrapped text
_WRAP = 74


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def _divider(char: str = "=", width: int = _WRAP + 2) -> None:
    print(char * width)


def _section(title: str) -> None:
    print()
    print(f"  {title}")
    print("  " + "-" * (len(title) + 2))


def _bullet(items: list, indent: str = "    ") -> None:
    if not items:
        print(f"{indent}(none identified)")
        return
    for item in items:
        _print_wrapped(f"* {item}", indent=indent)


def _print_wrapped(text: str, width: int = _WRAP, indent: str = "    ") -> None:
    """Word-wrap a paragraph at `width` characters, prefixing each line with `indent`."""
    words = text.split()
    line: list = []
    current_len = 0
    for word in words:
        token_len = len(word) + (1 if line else 0)
        if current_len + token_len > width and line:
            print(indent + " ".join(line))
            line = [word]
            current_len = len(word)
        else:
            line.append(word)
            current_len += token_len
    if line:
        print(indent + " ".join(line))


def _ask(prompt: str) -> str:
    """Prompt the user and return stripped input. Returns '' on Enter."""
    try:
        return input(f"  {prompt} ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\nAborted.")
        sys.exit(0)


def _ask_int(prompt: str) -> int | None:
    """Prompt for an integer; return None if blank or invalid."""
    raw = _ask(prompt)
    if not raw:
        return None
    try:
        return int(raw.replace(",", "").replace(" ", ""))
    except ValueError:
        return None


def _ask_float(prompt: str) -> float | None:
    """Prompt for a float; return None if blank or invalid."""
    raw = _ask(prompt)
    if not raw:
        return None
    try:
        return float(raw.replace(",", "").replace("$", "").replace(" ", ""))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Founder questionnaire
# ---------------------------------------------------------------------------


def ask_founder_questions(idea: str) -> FounderInputs:
    """
    Run the 5-question founder validation questionnaire.

    Each question is skippable with Enter.  Computes TAM from Q2a x Q2b and
    displays the LTV:CAC ratio immediately after Q5.

    Args:
        idea: The startup idea (used for contextual prompts).

    Returns:
        Populated FounderInputs instance (all fields optional).
    """
    print()
    _divider("-")
    print("  FOUNDER QUESTIONNAIRE  (press Enter to skip any question)")
    _divider("-")
    print()

    # Q1 — problem evidence
    print("  Q1. Are people actively struggling with the problem you're solving?")
    problem_validation = _ask("     If yes, describe how:")

    # Q2 — market size
    print()
    print("  Q2. Market size estimate:")
    potential_customers = _ask_int("     Q2a. How many people could realistically be your customers? (e.g. 500000):")
    willingness_to_pay = _ask_float("     Q2b. How much would each pay per year in USD? (e.g. 120):")

    tam: float | None = None
    if potential_customers and willingness_to_pay:
        tam = potential_customers * willingness_to_pay
        print(f"          -> Estimated TAM = ${tam:,.0f}")

    # Q3 — solution description
    print()
    print("  Q3. Describe your solution and how it's better than what currently exists:")
    solution_description = _ask("    ")

    # Q4 — unfair advantage
    print()
    print("  Q4. What is your unfair advantage or secret as a founder in this space?")
    unfair_advantage = _ask("    ")

    # Q5 — unit economics
    print()
    print("  Q5. Unit economics:")
    ltv = _ask_float("     Q5a. Estimated customer Lifetime Value (LTV) in USD? (Enter if unknown):")
    cac = _ask_float("     Q5b. Estimated Customer Acquisition Cost (CAC) in USD? (Enter if unknown):")

    if ltv is not None and cac is not None and cac > 0:
        ratio = ltv / cac
        if ratio >= 3:
            verdict = "PURSUE"
        else:
            verdict = "DO NOT PURSUE"
        print(f"          -> LTV:CAC ratio = {ratio:.1f}:1  ->  {verdict}")
    elif ltv is not None or cac is not None:
        print("          -> LTV:CAC ratio = UNKNOWN -- WORTH TESTING")

    print()
    _divider("-")

    return FounderInputs(
        problem_validation=problem_validation,
        potential_customers=potential_customers,
        willingness_to_pay=willingness_to_pay,
        tam=tam,
        solution_description=solution_description,
        unfair_advantage=unfair_advantage,
        ltv=ltv,
        cac=cac,
    )


# ---------------------------------------------------------------------------
# Main report printer
# ---------------------------------------------------------------------------


def print_result(result: AnalyzeResponse) -> None:
    """
    Print the full deep intelligence analysis report to stdout.

    Args:
        result: Fully populated AnalyzeResponse object from the pipeline.
    """
    print()
    _divider("=")
    print("       STARTUP IDEA -- DEEP INTELLIGENCE REPORT")
    _divider("=")
    print()
    print(f"  Idea: {result.idea}")
    print()

    # -- Scores ---------------------------------------------------------------
    _section("VALIDATION SCORES")
    print(f"    Uniqueness          :  {result.uniqueness:>3}/100  (high = good)")
    print(f"    Market Competition  :  {result.market_competition:>3}/100  (low  = good)")
    print(f"    Execution Difficulty:  {result.execution_difficulty:>3}/100  (low  = good)")
    print(f"    Risk                :  {result.risk:>3}/100  (low  = good)")
    print(f"    Viability           :  {result.viability:>3}/100  (high = good)")

    # -- Search angles --------------------------------------------------------
    _section(f"SEARCH ANGLES EXPLORED  ({len(result.search_angles)})")
    for q in result.search_angles:
        print(f"    - {q}")

    # -- Founder validation ---------------------------------------------------
    fi = result.founder_inputs
    ue = result.unit_economics
    if fi or ue:
        _section("FOUNDER VALIDATION")
        print()

        problem_text = fi.problem_validation if fi and fi.problem_validation else "(not provided)"
        print(f"    Problem evidence   : ", end="")
        _print_wrapped(problem_text, indent="                       ")

        if fi and fi.tam is not None:
            customers = fi.potential_customers or 0
            wtp = fi.willingness_to_pay or 0.0
            print(f"    TAM estimate       : ${fi.tam:,.0f}  ({customers:,} customers x ${wtp:.0f}/yr)")
        elif fi and fi.potential_customers:
            print(f"    TAM estimate       : (willingness to pay not provided)")
        else:
            print(f"    TAM estimate       : (not provided)")

        ten_x = result.ten_x_assessment if result.ten_x_assessment else "(no solution described)"
        print(f"    10x assessment     : ", end="")
        _print_wrapped(ten_x, indent="                       ")

        adv_text = fi.unfair_advantage if fi and fi.unfair_advantage else "(not provided)"
        print(f"    Unfair advantage   : ", end="")
        _print_wrapped(adv_text, indent="                       ")

        if ue:
            status_label = {
                "pursue": "PURSUE",
                "do_not_pursue": "DO NOT PURSUE",
                "test": "WORTH TESTING",
            }.get(ue.status, ue.status.upper())
            ratio_str = f"  (ratio {ue.ratio:.1f}:1)" if ue.ratio is not None else ""
            print(f"    Unit economics     : {status_label}{ratio_str}")
            _print_wrapped(f"  {ue.reason}", indent="                       ")

    # -- Market metrics -------------------------------------------------------
    _section("MARKET METRICS")
    mm = result.market_metrics
    print(f"    Market maturity        : {mm.market_maturity}")
    print(f"    Barrier to entry       : {mm.barrier_to_entry}")
    print(f"    Monetisation difficulty: {mm.monetisation_difficulty}")
    print(f"    Investor interest      : {mm.investor_interest}")
    print(f"    Estimated market size  : {mm.estimated_market_size}")

    # -- SWOT -----------------------------------------------------------------
    _section("SWOT ANALYSIS  (framed for a new entrant)")
    print()
    print("    STRENGTHS:")
    _bullet(result.swot.strengths)
    print()
    print("    WEAKNESSES:")
    _bullet(result.swot.weaknesses)
    print()
    print("    OPPORTUNITIES:")
    _bullet(result.swot.opportunities)
    print()
    print("    THREATS:")
    _bullet(result.swot.threats)

    # -- Competitor flat list -------------------------------------------------
    _section(f"IDENTIFIED COMPETITORS  ({len(result.competitors)})")
    if result.competitors:
        for name in result.competitors:
            print(f"    * {name}")
    else:
        print("    (none identified)")

    # -- Competitor deep profiles ---------------------------------------------
    if result.competitor_profiles:
        _section("COMPETITOR DEEP PROFILES")

        active = [p for p in result.competitor_profiles if p.status in ("active", "acquired")]
        dead = [p for p in result.competitor_profiles if p.status == "shutdown"]

        if active:
            print()
            print("  -- ACTIVE / ACQUIRED PLAYERS --")
            for profile in active:
                _print_profile(profile)

        if dead:
            print()
            print("  -- FAILED / SHUTDOWN PLAYERS --")
            for profile in dead:
                _print_profile(profile)

    # -- Summary --------------------------------------------------------------
    _section("ANALYSIS SUMMARY")
    print()
    _print_wrapped(result.summary, indent="    ")

    print()
    _divider("=")
    print()


def _print_profile(profile: CompetitorProfile) -> None:
    """Render a single CompetitorProfile block."""
    status_tag = {
        "active": "[ACTIVE]",
        "acquired": "[ACQUIRED]",
        "shutdown": "[SHUTDOWN]",
    }.get(profile.status, f"[{profile.status.upper()}]")

    print()
    print(f"    {status_tag}  {profile.name}")
    print("    " + "." * 50)

    if profile.status in ("active", "acquired") and profile.how_they_grew:
        print("    How they grew:")
        _print_wrapped(profile.how_they_grew, indent="      ")

    if profile.current_gaps:
        print("    Known gaps in their solution:")
        _bullet(profile.current_gaps, indent="      ")
    elif profile.status in ("active", "acquired"):
        print("    Known gaps : None identified from available research")

    if profile.status == "shutdown":
        if profile.shutdown_reasons:
            print("    Why they failed:")
            _bullet(profile.shutdown_reasons, indent="      ")
        else:
            print("    Why they failed: Reasons unclear from available data")

    if profile.key_lesson:
        print("    Lesson for founders:")
        _print_wrapped(profile.key_lesson, indent="      ")


# ---------------------------------------------------------------------------
# CLI entry-point
# ---------------------------------------------------------------------------


def main() -> None:
    """
    Interactive CLI entry-point for the Startup Idea Validator.

    Prompts the user for a startup idea, runs the founder questionnaire,
    executes the full pipeline, and prints a rich formatted report.
    """
    print()
    print("  Startup Idea Validator -- Deep Intelligence Edition")
    print("  Powered by Exa Search + Claude AI")
    print("-" * 52)
    print()

    try:
        idea = input("Enter your startup idea: ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\nAborted.")
        sys.exit(0)

    if not idea:
        print("Error: Startup idea cannot be empty.")
        sys.exit(1)

    # Run the founder questionnaire
    founder_inputs = ask_founder_questions(idea)

    print()
    print("Analysing your idea...")
    print("(Running multi-angle research + forum insights + deep AI analysis.)")
    print("(This may take 60-120 seconds.)")
    print()

    try:
        result = run_pipeline(idea, founder_inputs)
        print_result(result)
    except ValueError as exc:
        print(f"\nConfiguration Error: {exc}")
        sys.exit(1)
    except Exception as exc:
        logger.error("CLI pipeline error: %s", exc, exc_info=True)
        print(f"\nError: Analysis failed -- {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
