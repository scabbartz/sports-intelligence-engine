"""
Squat Depth Calculator.

Measures how low the athlete descends during a squat movement.
Normalised by standing height to account for different body sizes.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

_MIN_VALID_FRAMES = 10


class SquatDepthCalculator(MetricCalculator):
    """Squat depth as a fraction of standing height.

    hip_height = Z-coordinate of mid-hip (landmarks 23, 24)
    ankle_height = Z-coordinate of mid-ankle (landmarks 27, 28)

    For each frame:
        depth = (hip_height(t) - ankle_height) / (standing_hip - ankle)

    where standing_hip is the maximum hip height across all frames.
    The final value is the *minimum* depth observed (i.e. deepest point).
    A ratio of 0.5 means the hips descend to 50 % of standing height.
    """

    METRIC_ID = "squat_depth"
    UNIT = "ratio"
    VALID_RANGE = (0.0, 2.0)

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

        # Midpoints (N, 3)
        mid_hip = (skeleton_3d[:, 23, :3] + skeleton_3d[:, 24, :3]) / 2.0
        mid_ankle = (skeleton_3d[:, 27, :3] + skeleton_3d[:, 28, :3]) / 2.0

        hip_z = mid_hip[:, 2].astype(np.float64)
        ankle_z = mid_ankle[:, 2].astype(np.float64)

        # Check for NaN in the Z positions
        if np.any(np.isnan(hip_z)) or np.any(np.isnan(ankle_z)):
            # Drop NaN frames
            nan_mask = np.isnan(hip_z) | np.isnan(ankle_z)
            valid_mask = ~nan_mask
            valid_frames = np.where(valid_mask)[0]
            if len(valid_frames) < _MIN_VALID_FRAMES:
                return MetricResult(
                    self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
                )
            hip_z = hip_z[valid_mask]
            ankle_z = ankle_z[valid_mask]
        else:
            valid_frames = np.arange(N)

        standing_hip = float(np.max(hip_z))

        leg_length = standing_hip - float(np.mean(ankle_z))
        if leg_length <= 0:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (valid_frames[0], valid_frames[-1])
            )

        depths = (hip_z - ankle_z) / leg_length
        min_depth = float(np.min(depths))

        if min_depth < self.VALID_RANGE[0] or min_depth > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, min_depth, self.UNIT, "OUT_OF_RANGE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )
        return MetricResult(
            self.METRIC_ID, min_depth, self.UNIT, "OK",
            (int(valid_frames[0]), int(valid_frames[-1]))
        )
