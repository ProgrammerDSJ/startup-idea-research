"""
Math utilities for the scoring module.

Provides clamp_score, normalize, and weighted_average as clean
primitives used by the 5-metric scoring formulas.
"""

import math
from typing import List, Tuple


def clamp_score(value: float) -> int:
    """
    Clamp a float to [0, 100] and return as int.

    Args:
        value: Raw numeric score (may be outside [0, 100]).

    Returns:
        Integer score clamped to [0, 100].

    Raises:
        ValueError: If value is NaN or infinite.
    """
    if not math.isfinite(value):
        raise ValueError(f"clamp_score requires a finite value, got {value!r}")
    return int(max(0.0, min(100.0, value)))


def normalize(value: float, min_val: float, max_val: float) -> float:
    """
    Map a value from [min_val, max_val] to [0, 1].

    Args:
        value:   The input value to normalize.
        min_val: The minimum of the input range.
        max_val: The maximum of the input range.

    Returns:
        Normalized float in [0, 1], clamped at boundaries.

    Raises:
        ValueError: If min_val >= max_val.
    """
    if min_val >= max_val:
        raise ValueError(
            f"normalize requires min_val < max_val, got {min_val} >= {max_val}"
        )
    return max(0.0, min(1.0, (value - min_val) / (max_val - min_val)))


def weighted_average(pairs: List[Tuple[float, float]]) -> float:
    """
    Compute sum(weight * value) / sum(weights).

    Args:
        pairs: List of (weight, value) tuples.

    Returns:
        Weighted average as a float.

    Raises:
        ValueError: If pairs is empty, total weight is zero, or any weight is negative.
    """
    if not pairs:
        raise ValueError("weighted_average requires at least one (weight, value) pair")

    total_weight = 0.0
    total_sum = 0.0
    for weight, value in pairs:
        if weight < 0:
            raise ValueError(f"weighted_average requires non-negative weights, got {weight}")
        total_weight += weight
        total_sum += weight * value

    if total_weight == 0.0:
        raise ValueError("weighted_average: total weight is zero")

    return total_sum / total_weight
