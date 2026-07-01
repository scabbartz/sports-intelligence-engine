"""
Knee Alignment Calculator.

Measures frontal-plane knee valgus/varus by computing the
perpendicular distance from the knee landmark to the line
connecting hip and ankle in the XY (frontal) plane.

A larger distance indicates poorer alignment.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

_MIN_VALID_FRAMES = 10


class KneeAlignmentCalculator(MetricCalculator):
    """Frontal-plane knee alignment (valgus / varus deviation).

    For each side:
        distance = perpendicular distance from knee(25/26)
                   to the hip(23/24)-ankle(27/28) line in the XY plane.

    The result is the *mean* distance across all valid frames.
    """

    METRIC_ID_LEFT = "knee_alignment_left"
    METRIC_ID_RIGHT = "knee_alignment_right"
    UNIT = "mm"
    VALID_RANGE = (0.0, 200.0)

    def __init__(self, side: str = "left"):
        if side not in ("left", "right"):
            raise ValueError("side must be 'left' or 'right'")
        self.side = side
        self.metric_id = (
            self.METRIC_ID_LEFT if side == "left" else self.METRIC_ID_RIGHT
        )

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        if skeleton_3d is None or skeleton_3d.size == 0:
            return MetricResult(
                self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        N = skeleton_3d.shape[0]
        if N < _MIN_VALID_FRAMES:
            return MetricResult(
                self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        hip_idx = 23 if self.side == "left" else 24
        knee_idx = 25 if self.side == "left" else 26
        ankle_idx = 27 if self.side == "left" else 28

        hip = skeleton_3d[:, hip_idx, :3].astype(np.float64)
        knee = skeleton_3d[:, knee_idx, :3].astype(np.float64)
        ankle = skeleton_3d[:, ankle_idx, :3].astype(np.float64)

        # Drop frames with NaN
        nan_mask = (
            np.any(np.isnan(hip), axis=1)
            | np.any(np.isnan(knee), axis=1)
            | np.any(np.isnan(ankle), axis=1)
        )
        valid_mask = ~nan_mask
        valid_frames = np.where(valid_mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(
                self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        hip = hip[valid_mask]
        knee = knee[valid_mask]
        ankle = ankle[valid_mask]

        # Work in XY plane only
        hip_xy = hip[:, :2]
        knee_xy = knee[:, :2]
        ankle_xy = ankle[:, :2]

        # Vector from hip to ankle
        ha = ankle_xy - hip_xy  # (M, 2)
        # Vector from hip to knee
        hk = knee_xy - hip_xy  # (M, 2)

        # Perpendicular distance = |hk × ha| / |ha|
        cross = np.abs(hk[:, 0] * ha[:, 1] - hk[:, 1] * ha[:, 0])
        ha_norm = np.linalg.norm(ha, axis=1) + 1e-9
        distances = cross / ha_norm

        mean_dist = float(np.mean(distances))
        if mean_dist < self.VALID_RANGE[0] or mean_dist > self.VALID_RANGE[1]:
            return MetricResult(
                self.metric_id, mean_dist, self.UNIT, "OUT_OF_RANGE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )
        return MetricResult(
            self.metric_id, mean_dist, self.UNIT, "OK",
            (int(valid_frames[0]), int(valid_frames[-1]))
        )
