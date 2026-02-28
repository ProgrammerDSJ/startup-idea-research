"""
FastAPI router for the /analyze endpoint.

Accepts a startup idea via POST, delegates to the pipeline, and returns
a structured JSON response. All error handling is surfaced as HTTP exceptions
so API clients receive machine-readable error detail.
"""

from fastapi import APIRouter, HTTPException, status

from ..engine.pipeline import run_pipeline
from ..models.schema import AnalyzeRequest, AnalyzeResponse
from ..utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze a startup idea",
    description=(
        "Accepts a startup idea string, runs the full validation pipeline "
        "(web research → competitor extraction → scoring → summary), "
        "and returns 5 metric scores (uniqueness, market competition, execution difficulty, risk, viability) plus a narrative explanation."
    ),
)
async def analyze_idea(request: AnalyzeRequest) -> AnalyzeResponse:
    """
    Validate a startup idea and return structured analysis scores.

    Args:
        request: :class:`~app.models.schema.AnalyzeRequest` with the idea string.

    Returns:
        :class:`~app.models.schema.AnalyzeResponse` with all metrics and summary.

    Raises:
        HTTPException 422: Pydantic validation failure (auto-raised by FastAPI).
        HTTPException 500: Unhandled pipeline error.
    """
    logger.info("POST /analyze received — idea: '%s'", request.idea)

    try:
        result: AnalyzeResponse = run_pipeline(request.idea, request.founder_inputs)
        logger.info(
            "POST /analyze success -- uniqueness=%d comp=%d exec=%d risk=%d viability=%d competitors=%d",
            result.uniqueness,
            result.market_competition,
            result.execution_difficulty,
            result.risk,
            result.viability,
            len(result.competitors),
        )
        return result

    except ValueError as exc:
        logger.error("Configuration error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.error("Pipeline error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis pipeline failed: {exc}",
        ) from exc
