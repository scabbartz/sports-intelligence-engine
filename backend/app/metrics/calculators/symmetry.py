"""
Symmetry Calculator (generic).

Computes a left/right symmetry ratio for any paired metric.
Given two values (left_val, right_val), returns:
    ratio = min(left, right) / max(left, right)

1.0 = perfect symmetry, 0.0 = maximal asymmetry.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult


class SymmetryCalculator(MetricCalculator):
    """Generic left-right symmetry ratio.

    This calculator is designed to be composed with other calculators.
    It takes pre-computed left/right metric values and returns the
    symmetry ratio.

    In practice, the orchestration layer should compute both sides
    of a paired metric and feed the results here.
    """

    METRIC_ID = "symmetry"
    UNIT = "ratio"
    VALID_RANGE = (0.0, 1.0)

    def __init__(self, paired_metric_id: str):
        """
        Parameters
        ----------
        paired_metric_id : str
            The metric_id for which symmetry is computed.
            The result metric_id will be "{paired_metric_id}_symmetry".
        """
        self.metric_id = f"{paired_metric_id}_symmetry"
        self._left_value: float | None = None
        self._right_value: float | None = None

    def set_left_value(self, value: float | None) -> None:
        """Set the left-side value of the paired metric."""
        self._left_value = value

    def set_right_value(self, value: float | None) -> None:
        """Set the right-side value of the paired metric."""
        self._right_value = value

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        """Compute symmetry ratio from pre-set left/right values.

        This method does NOT use skeleton_3d directly — it relies on
        values set via set_left_value() / set_right_value() before
        calling calculate().
        """
        if self._left_value is None or self._right_value is None:
            return MetricResult(
                self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        left = self._left_value
        right = self._right_value

        if np.isnan(left) or np.isnan(right):
            return MetricResult(
                self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        denom = max(abs(left), abs(right))
        if denom < 1e-9:
            # Both values are effectively zero → perfect symmetry
            ratio = 1.0
        else:
            ratio = min(abs(left), abs(right)) / denom

        if ratio < self.VALID_RANGE[0] or ratio > self.VALID_RANGE[1]:
            return MetricResult(
                self.metric_id, ratio, self.UNIT, "OUT_OF_RANGE", (0, 0)
            )
        return MetricResult(
            self.metric_id, ratio, self.UNIT, "OK", (0, 0)
        )
