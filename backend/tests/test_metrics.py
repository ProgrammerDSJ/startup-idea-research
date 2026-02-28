"""
Pytest suite for the 5 metric scoring formulas and math utilities.

Run with: cd backend && venv/Scripts/python -m pytest tests/test_metrics.py -v
No external dependencies required.
"""

import math
import pytest

from app.utils.math_utils import clamp_score, normalize, weighted_average
from app.engine.scoring import (
    compute_uniqueness,
    compute_market_competition,
    compute_execution_difficulty,
    compute_risk,
    compute_viability,
    compute_all_scores,
)


# ===========================================================================
# 1. clamp_score
# ===========================================================================


class TestClampScore:
    def test_negative_clamped_to_zero(self):
        assert clamp_score(-50) == 0

    def test_over_100_clamped_to_100(self):
        assert clamp_score(150) == 100

    def test_exact_zero(self):
        assert clamp_score(0.0) == 0

    def test_exact_100(self):
        assert clamp_score(100.0) == 100

    def test_midrange(self):
        assert clamp_score(55.7) == 55

    def test_nan_raises(self):
        with pytest.raises(ValueError):
            clamp_score(float("nan"))

    def test_inf_raises(self):
        with pytest.raises(ValueError):
            clamp_score(float("inf"))

    def test_neg_inf_raises(self):
        with pytest.raises(ValueError):
            clamp_score(float("-inf"))


# ===========================================================================
# 2. normalize
# ===========================================================================


class TestNormalize:
    def test_midpoint(self):
        assert normalize(50, 0, 100) == pytest.approx(0.5)

    def test_min_maps_to_zero(self):
        assert normalize(0, 0, 100) == pytest.approx(0.0)

    def test_max_maps_to_one(self):
        assert normalize(100, 0, 100) == pytest.approx(1.0)

    def test_below_min_clamped(self):
        assert normalize(-10, 0, 100) == pytest.approx(0.0)

    def test_above_max_clamped(self):
        assert normalize(200, 0, 100) == pytest.approx(1.0)

    def test_equal_min_max_raises(self):
        with pytest.raises(ValueError):
            normalize(5, 5, 5)

    def test_min_greater_than_max_raises(self):
        with pytest.raises(ValueError):
            normalize(5, 10, 5)


# ===========================================================================
# 3. weighted_average
# ===========================================================================


class TestWeightedAverage:
    def test_equal_weights(self):
        result = weighted_average([(1.0, 30.0), (1.0, 70.0)])
        assert result == pytest.approx(50.0)

    def test_unequal_weights(self):
        # 0.7*100 + 0.3*0 = 70
        result = weighted_average([(0.7, 100.0), (0.3, 0.0)])
        assert result == pytest.approx(70.0)

    def test_single_pair(self):
        result = weighted_average([(2.0, 42.0)])
        assert result == pytest.approx(42.0)

    def test_zero_total_weight_raises(self):
        with pytest.raises(ValueError):
            weighted_average([(0.0, 50.0)])

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            weighted_average([])

    def test_negative_weight_raises(self):
        with pytest.raises(ValueError):
            weighted_average([(-1.0, 50.0)])


# ===========================================================================
# 4. compute_uniqueness
# ===========================================================================


class TestComputeUniqueness:
    def test_all_zeros_returns_100(self):
        # No similarity = fully unique
        assert compute_uniqueness(0.0, 0.0, 0.0) == 100

    def test_all_ones_returns_0(self):
        # Maximum similarity = zero uniqueness
        assert compute_uniqueness(1.0, 1.0, 1.0) == 0

    def test_midrange_in_bounds(self):
        result = compute_uniqueness(0.5, 0.5, 0.5)
        assert 0 <= result <= 100

    def test_weighted_formula(self):
        # weighted_sim = 0.5*0.4 + 0.3*0.5 + 0.2*0.3 = 0.2 + 0.15 + 0.06 = 0.41
        # uniqueness = clamp(100 * (1 - 0.41)) = clamp(59) = 59
        result = compute_uniqueness(0.4, 0.5, 0.3)
        assert result == 59


# ===========================================================================
# 5. compute_market_competition
# ===========================================================================


class TestComputeMarketCompetition:
    def test_all_zeros_returns_0(self):
        # No competition at all
        assert compute_market_competition(0.0, 0.0, 0.0) == 0

    def test_all_ones_returns_100(self):
        # Maximum competition
        assert compute_market_competition(1.0, 1.0, 1.0) == 100

    def test_midrange_in_bounds(self):
        result = compute_market_competition(0.5, 0.5, 0.5)
        assert 0 <= result <= 100

    def test_weighted_formula(self):
        # 0.4*0.5 + 0.3*0.6 + 0.3*0.4 = 0.2 + 0.18 + 0.12 = 0.5
        # clamp(100 * 0.5) = 50
        result = compute_market_competition(0.5, 0.6, 0.4)
        assert result == 50


# ===========================================================================
# 6. compute_execution_difficulty
# ===========================================================================


class TestComputeExecutionDifficulty:
    def test_all_zeros_returns_0(self):
        assert compute_execution_difficulty(0.0, 0.0, 0.0, 0.0) == 0

    def test_all_ones_returns_100(self):
        assert compute_execution_difficulty(1.0, 1.0, 1.0, 1.0) == 100

    def test_known_spot_check(self):
        # 0.35*0.6 + 0.25*0.4 + 0.20*0.3 + 0.20*0.5
        # = 0.21 + 0.10 + 0.06 + 0.10 = 0.47
        # clamp(100 * 0.47) = 47
        result = compute_execution_difficulty(0.6, 0.4, 0.3, 0.5)
        assert result == 47

    def test_midrange_in_bounds(self):
        result = compute_execution_difficulty(0.5, 0.5, 0.5, 0.5)
        assert 0 <= result <= 100


# ===========================================================================
# 7. compute_risk
# ===========================================================================


class TestComputeRisk:
    def test_all_zeros_returns_0(self):
        assert compute_risk(0.0, 0.0, 0.0, 0.0, 0.0) == 0

    def test_all_ones_returns_100(self):
        assert compute_risk(1.0, 1.0, 1.0, 1.0, 1.0) == 100

    def test_known_spot_check(self):
        # 0.25*0.4 + 0.25*0.5 + 0.20*0.3 + 0.15*0.6 + 0.15*0.4
        # = 0.10 + 0.125 + 0.06 + 0.09 + 0.06 = 0.435
        # clamp(100 * 0.435) = 43 (int truncation via clamp_score)
        result = compute_risk(0.4, 0.5, 0.3, 0.6, 0.4)
        assert result == 43

    def test_midrange_in_bounds(self):
        result = compute_risk(0.5, 0.5, 0.5, 0.5, 0.5)
        assert 0 <= result <= 100


# ===========================================================================
# 8. compute_viability
# ===========================================================================


class TestComputeViability:
    def test_all_good_conditions_high(self):
        # Low risk=0, high uniqueness=100, low competition=0, high market=100, high fit=100
        result = compute_viability(0, 100, 0, 100, 100)
        assert result == 100

    def test_all_bad_conditions_low(self):
        # Max risk=100, zero uniqueness=0, max competition=100, no market=0, no fit=0
        result = compute_viability(100, 0, 100, 0, 0)
        assert result == 0

    def test_output_in_bounds(self):
        for _ in range(10):
            result = compute_viability(50, 50, 50, 50, 50)
            assert 0 <= result <= 100

    def test_known_spot_check(self):
        # 0.30*(100-60) + 0.25*70 + 0.20*(100-40) + 0.15*80 + 0.10*65
        # = 0.30*40 + 0.25*70 + 0.20*60 + 0.15*80 + 0.10*65
        # = 12 + 17.5 + 12 + 12 + 6.5 = 60
        result = compute_viability(60, 70, 40, 80, 65)
        assert result == 60


# ===========================================================================
# 9. compute_all_scores
# ===========================================================================


_SAMPLE_METRIC_INPUTS = {
    "semantic_similarity": 0.3,
    "feature_overlap": 0.4,
    "problem_overlap": 0.2,
    "competitor_density": 0.5,
    "funding_strength": 0.4,
    "brand_strength": 0.3,
    "tech_complexity": 0.6,
    "integration_count_norm": 0.4,
    "regulatory_barrier": 0.3,
    "scalability_requirement": 0.5,
    "market_risk": 0.4,
    "execution_risk": 0.5,
    "financial_risk": 0.3,
    "adoption_risk": 0.4,
    "competition_risk": 0.4,
    "market_size_score": 65.0,
}


class TestComputeAllScores:
    def test_returns_five_keys(self):
        result = compute_all_scores(_SAMPLE_METRIC_INPUTS)
        expected_keys = {
            "uniqueness",
            "market_competition",
            "execution_difficulty",
            "risk",
            "viability",
        }
        assert set(result.keys()) == expected_keys

    def test_all_values_in_bounds(self):
        result = compute_all_scores(_SAMPLE_METRIC_INPUTS)
        for key, val in result.items():
            assert 0 <= val <= 100, f"{key}={val} out of [0,100]"

    def test_values_are_ints(self):
        result = compute_all_scores(_SAMPLE_METRIC_INPUTS)
        for key, val in result.items():
            assert isinstance(val, int), f"{key} should be int, got {type(val)}"

    def test_deterministic(self):
        r1 = compute_all_scores(_SAMPLE_METRIC_INPUTS)
        r2 = compute_all_scores(_SAMPLE_METRIC_INPUTS)
        assert r1 == r2

    def test_founder_fit_score_default_50(self):
        r_no_fit  = compute_all_scores(_SAMPLE_METRIC_INPUTS)
        r_50_fit  = compute_all_scores(_SAMPLE_METRIC_INPUTS, founder_fit_score=50.0)
        assert r_no_fit["viability"] == r_50_fit["viability"]

    def test_custom_founder_fit_affects_viability(self):
        r_low  = compute_all_scores(_SAMPLE_METRIC_INPUTS, founder_fit_score=0.0)
        r_high = compute_all_scores(_SAMPLE_METRIC_INPUTS, founder_fit_score=100.0)
        # Higher founder_fit_score should give >= viability
        assert r_high["viability"] >= r_low["viability"]

    def test_missing_keys_use_defaults(self):
        # Should not raise; missing metric_inputs default to 0.5
        result = compute_all_scores({})
        assert isinstance(result, dict)
        assert len(result) == 5


# ===========================================================================
# 10. Edge cases — invalid input values
# ===========================================================================


class TestEdgeCases:
    def test_uniqueness_clamped_above_1(self):
        # Values > 1.0 are valid inputs that just push the score to 0
        result = compute_uniqueness(2.0, 0.0, 0.0)
        assert result == 0

    def test_competition_clamped_above_1(self):
        # With all weights > 1 the weighted sum exceeds 1.0 -> clamped to 100
        result = compute_market_competition(2.0, 2.0, 2.0)
        assert result == 100

    def test_viability_extreme_inputs(self):
        # Very high risk and no uniqueness
        result = compute_viability(100, 0, 100, 0, 0)
        assert result == 0

    def test_compute_all_scores_with_extreme_values(self):
        extreme = {k: 1.0 for k in _SAMPLE_METRIC_INPUTS}
        extreme["market_size_score"] = 100.0
        result = compute_all_scores(extreme, founder_fit_score=100.0)
        for val in result.values():
            assert 0 <= val <= 100
