"""
Hip Stability Calculator (pelvic drop).

Measures the angle of the line connecting left and right hips
relative to horizontal in the frontal (XY) plane.
A larger angle indicates more pelvic drop during single-leg stance.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

_MIN_VALID_FRAMES = 10


class HipStabilityCalculator(MetricCalculator):
    """Pelvic drop angle from horizontal.

    Computes the angle of the left-hip(23) → right-hip(24) line
    in the XY (frontal) plane relative to the horizontal axis.
    Returns the peak absolute angle across all valid frames.
    """

    METRIC_ID = "hip_stability"
    UNIT = "deg"
    VALID_RANGE = (0.0, 45.0)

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

        left_hip = skeleton_3d[:, 23, :3].astype(np.float64)
        right_hip = skeleton_3d[:, 24, :3].astype(np.float64)

        nan_mask = np.any(np.isnan(left_hip), axis=1) | np.any(
            np.isnan(right_hip), axis=1
        )
        valid_mask = ~nan_mask
        valid_frames = np.where(valid_mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        left = left_hip[valid_mask]
        right = right_hip[valid_mask]

        # Hip line vector in XY plane
        hip_vec = right[:, :2] - left[:, :2]  # (M, 2)

        # Angle from horizontal (X-axis)
        # atan2(dy, dx) gives signed angle
        angles_rad = np.arctan2(hip_vec[:, 1], hip_vec[:, 0])
        angles_deg = np.degrees(angles_rad)

        # Peak absolute pelvic drop
        peak_angle = float(np.max(np.abs(angles_deg)))

        if peak_angle < self.VALID_RANGE[0] or peak_angle > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, peak_angle, self.UNIT, "OUT_OF_RANGE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )
        return MetricResult(
            self.METRIC_ID, peak_angle, self.UNIT, "OK",
            (int(valid_frames[0]), int(valid_frames[-1]))
        )
