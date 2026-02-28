"""
Application configuration loader.

Reads environment variables from the .env file located in the backend root
and exposes them as typed module-level constants.
"""

import os
import logging
from pathlib import Path

from dotenv import load_dotenv

# Resolve .env from backend/ root (two levels up from this file: app/ -> backend/)
_env_path: Path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_env_path)

# ---------------------------------------------------------------------------
# API Keys
# ---------------------------------------------------------------------------

SEARCH_API_KEY: str = os.getenv("SEARCH_API_KEY", "")   # kept for reference

# Exa search API key (primary search provider)
EXA_KEY: str = os.getenv("EXA_SEARCH_API", "")

# Reads CLAUDE_API_KEY from .env and exposes it as CLAUDE_KEY throughout the app
CLAUDE_KEY: str = os.getenv("CLAUDE_API_KEY", "")

# ---------------------------------------------------------------------------
# Runtime warnings for missing required keys
# ---------------------------------------------------------------------------

_log = logging.getLogger(__name__)

if not EXA_KEY:
    _log.warning(
        "EXA_SEARCH_API is not set. "
        "Create backend/.env based on backend/.env.example before running the pipeline."
    )

if not CLAUDE_KEY:
    _log.warning(
        "CLAUDE_API_KEY is not set. "
        "Competitor extraction will fall back to heuristic mode (less accurate). "
        "Add CLAUDE_API_KEY to backend/.env for AI-powered extraction."
    )
