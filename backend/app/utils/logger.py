"""
Centralized logging configuration for the Startup Idea Validator.

Provides a consistent logger factory used across all modules.
"""

import logging
import sys
from typing import Optional


def get_logger(name: str, level: Optional[int] = None) -> logging.Logger:
    """
    Create and configure a named logger with a stdout stream handler.

    Uses a consistent format across all modules:
      YYYY-MM-DD HH:MM:SS | LEVEL | module.name | message

    Args:
        name: The logger name, typically __name__ of the calling module.
        level: Optional logging level override. Defaults to INFO.

    Returns:
        Configured logging.Logger instance.
    """
    logger = logging.getLogger(name)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False

    logger.setLevel(level if level is not None else logging.INFO)
    return logger
