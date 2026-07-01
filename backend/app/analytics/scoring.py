"""
Scoring formula implementations.

Each scorer reads its configuration from a ScoreRegistry row's
``formula_config`` JSONB column and its ``output_range_min`` /
``output_range_max`` fields.  Raw metric values come from a
``{metric_id: metric_value}`` mapping.

All scorers normalise inputs to [0, 1], optionally invert, then
scale to [output_range_min, output_range_max].
"""

import logging
from abc import ABC, abstractmethod
from typing import Any, Optional

logger = logging.getLogger(__name__)


class BaseScorer(ABC):
    """Abstract base for score formula implementations.

    Subclasses receive the formula_config dict, output_range_min,
    and output_range_max from the score_registry row.
    """

    def __init__(
        self,
        formula_config: dict[str, Any],
        output_range_min: float = 0.0,
        output_range_max: float = 100.0,
    ) -> None:
        self.config = formula_config
        self.output_min = output_range_min
        self.output_max = output_range_max

    @abstractmethod
    def compute(self, mappings: dict[str, float]) -> Optional[float]:
        """Compute a score from raw metric values.

        Parameters
        ----------
        mappings : dict[str, float]
            Mapping of metric_id -> metric_value for all metrics in the session.

        Returns
        -------
        Optional[float]
            Score value or None when required data is missing.
        """
        ...

    def _normalise(self, raw: float, input_min: float, input_max: float) -> float:
        """Normalise *raw* into [0, 1] given the metric's expected range.

        Returns a clamped value in [0, 1].
        """
        if input_max == input_min:
            return 0.0
        normalised = (raw - input_min) / (input_max - input_min)
        return max(0.0, min(1.0, normalised))

    def _scale_output(self, normalised: float) -> float:
        """Map a [0, 1] value to [output_min, output_max]."""
        return normalised * (self.output_max - self.output_min) + self.output_min


class WeightedAverageScorer(BaseScorer):
    """Weighted-average scorer.

    formula_config shape::

        {
            "components": [
                {
                    "metric_id": "knee_angle_left",
                    "weight": 0.2,
                    "input_min": 0.0,
                    "input_max": 180.0,
                    "invert": false       # optional, default false
                },
                ...
            ]
        }

    Missing metrics cause the scorer to return None (DATA_NOT_AVAILABLE).
    """

    def compute(self, mappings: dict[str, float]) -> Optional[float]:
        components: list[dict] = self.config.get("components", [])
        if not components:
            logger.warning("WeightedAverageScorer: no components in config.")
            return None

        weighted_sum = 0.0
        weight_total = 0.0

        for comp in components:
            metric_id = comp["metric_id"]
            weight = comp["weight"]
            input_min = comp.get("input_min", 0.0)
            input_max = comp.get("input_max", 1.0)
            invert = comp.get("invert", False)

            raw_value = mappings.get(metric_id)
            if raw_value is None:
                logger.warning(
                    "WeightedAverageScorer: metric '%s' missing in session — "
                    "returning None.",
                    metric_id,
                )
                return None

            normalised = self._normalise(raw_value, input_min, input_max)
            if invert:
                normalised = 1.0 - normalised

            weighted_sum += normalised * weight
            weight_total += weight

        if weight_total == 0:
            return None

        # Weighted average in [0, 1]
        avg = weighted_sum / weight_total
        return self._scale_output(avg)


class LinearMapScorer(BaseScorer):
    """Linear-map scorer for single-metric scores.

    formula_config shape::

        {
            "metric_id": "jump_height",
            "input_min": 0.0,
            "input_max": 0.8,
            "invert": false       # optional, default false
        }

    Returns None when the metric is missing.
    """

    def compute(self, mappings: dict[str, float]) -> Optional[float]:
        metric_id = self.config.get("metric_id")
        if not metric_id:
            logger.warning("LinearMapScorer: no metric_id in config.")
            return None

        raw_value = mappings.get(metric_id)
        if raw_value is None:
            logger.warning(
                "LinearMapScorer: metric '%s' missing — returning None.",
                metric_id,
            )
            return None

        input_min = self.config.get("input_min", 0.0)
        input_max = self.config.get("input_max", 1.0)
        invert = self.config.get("invert", False)

        normalised = self._normalise(raw_value, input_min, input_max)
        if invert:
            normalised = 1.0 - normalised

        return self._scale_output(normalised)


class ThresholdBandScorer(BaseScorer):
    """Threshold-band scorer for future use.

    formula_config shape::

        {
            "metric_id": "some_metric",
            "bands": [
                {"max": 10.0, "score": 20},
                {"max": 20.0, "score": 40},
                {"max": 30.0, "score": 60},
                {"max": 40.0, "score": 80},
                {"max": 100.0, "score": 100}
            ]
        }

    Bands are sorted by ``max`` ascending.  The first band whose
    ``max`` is >= the raw metric value determines the output score.
    Returns None when the metric is missing.
    """

    def compute(self, mappings: dict[str, float]) -> Optional[float]:
        metric_id = self.config.get("metric_id")
        if not metric_id:
            logger.warning("ThresholdBandScorer: no metric_id in config.")
            return None

        raw_value = mappings.get(metric_id)
        if raw_value is None:
            logger.warning(
                "ThresholdBandScorer: metric '%s' missing — returning None.",
                metric_id,
            )
            return None

        bands: list[dict] = self.config.get("bands", [])
        if not bands:
            logger.warning("ThresholdBandScorer: no bands in config.")
            return None

        # Sort bands by max threshold ascending
        sorted_bands = sorted(bands, key=lambda b: b["max"])

        for band in sorted_bands:
            if raw_value <= band["max"]:
                return float(band["score"])

        # Fall back to the highest band's score if above all thresholds
        return float(sorted_bands[-1]["score"])
