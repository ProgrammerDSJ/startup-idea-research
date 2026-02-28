"""
FastAPI application factory for the Startup Idea Validator.

Registers middleware, routers, and lifecycle hooks.
Run with:
    uvicorn app.main:app --reload           # development
    uvicorn app.main:app --host 0.0.0.0 --port 8000   # production
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routes.analyze import router as analyze_router
from .utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Startup Idea Validator",
    description=(
        "Evaluates startup ideas using web research and scoring algorithms. "
        "Returns uniqueness, risk, and competition scores alongside a curated "
        "list of existing competitors and a plain-English analysis summary."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # Restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

app.include_router(analyze_router)

# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


@app.get("/health", tags=["system"], summary="Health check")
async def health_check() -> dict:
    """
    Lightweight endpoint to confirm the server is running.

    Returns:
        JSON with ``status`` and ``version`` fields.
    """
    logger.debug("Health check requested")
    return {"status": "ok", "version": "1.0.0"}


# ---------------------------------------------------------------------------
# Dev entry-point (python -m app.main)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    logger.info("Starting Startup Idea Validator server on http://0.0.0.0:5000")
    uvicorn.run("app.main:app", host="0.0.0.0", port=5000, reload=True)
