"""
Height Calculator.

Estimates athlete height from the vertical distance between
the nose (landmark 0) and the ankle midpoint (landmarks 27+28).
Uses the maximum value across all frames.

Valid range: 1000–2500 mm.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

_MIN_VALID_FRAMES = 10


class HeightCalculator(MetricCalculator):
    """Athlete height from nose-to-ankle vertical distance.

    Returns the maximum observed value in mm.
    """

    METRIC_ID = "height"
    UNIT = "mm"
    VALID_RANGE = (1000.0, 2500.0)

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        if skeleton_3d is None or skeleton_3d.size == 0:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        N = skeleton_3d.shape[0]
        if N < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        nose_z = skeleton_3d[:, 0, 2].astype(np.float64)
        mid_ankle_z = (
            skeleton_3d[:, 27, 2].astype(np.float64)
            + skeleton_3d[:, 28, 2].astype(np.float64)
        ) / 2.0

        nan_mask = np.isnan(nose_z) | np.isnan(mid_ankle_z)
        valid_mask = ~nan_mask
        valid_frames = np.where(valid_mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        height_mm = nose_z[valid_mask] - mid_ankle_z[valid_mask]
        max_height = float(np.max(height_mm))

        if max_height < self.VALID_RANGE[0] or max_height > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, max_height, self.UNIT, "OUT_OF_RANGE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )
        return MetricResult(
            self.METRIC_ID, max_height, self.UNIT, "OK",
            (int(valid_frames[0]), int(valid_frames[-1]))
        )
