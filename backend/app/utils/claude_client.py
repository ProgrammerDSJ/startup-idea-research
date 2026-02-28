"""
Thin wrapper around the Anthropic SDK for Claude Haiku.

Model: claude-haiku-4-5-20251001
Auth: CLAUDE_KEY from config (CLAUDE_API_KEY in .env)
"""
import anthropic

from ..config import CLAUDE_KEY
from ..utils.logger import get_logger

logger = get_logger(__name__)

MODEL_ID = "claude-haiku-4-5-20251001"


def call_claude(prompt: str, max_tokens: int = 1024) -> str:
    """
    Call Claude Haiku via the Anthropic SDK.

    Args:
        prompt:     The user-turn text to send.
        max_tokens: Maximum response tokens (default 1024).

    Returns:
        The model's response text (stripped).

    Raises:
        RuntimeError if CLAUDE_KEY is missing or the API call fails.
    """
    if not CLAUDE_KEY:
        raise RuntimeError(
            "CLAUDE_API_KEY is not configured. "
            "Add it to backend/.env and restart the server."
        )

    try:
        client = anthropic.Anthropic(api_key=CLAUDE_KEY)
        response = client.messages.create(
            model=MODEL_ID,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text.strip()
    except anthropic.AuthenticationError as exc:
        logger.error("Claude authentication failed -- check CLAUDE_API_KEY in .env: %s", exc)
        raise RuntimeError(f"Claude auth error: {exc}") from exc
    except anthropic.NotFoundError as exc:
        logger.error("Claude model not found (%s): %s", MODEL_ID, exc)
        raise RuntimeError(f"Claude model error ({MODEL_ID}): {exc}") from exc
    except anthropic.RateLimitError as exc:
        logger.error("Claude rate limit hit: %s", exc)
        raise RuntimeError(f"Claude rate limit: {exc}") from exc
    except Exception as exc:
        logger.error("Claude API call failed: %s", exc, exc_info=True)
        raise RuntimeError(f"Claude API error: {exc}") from exc
