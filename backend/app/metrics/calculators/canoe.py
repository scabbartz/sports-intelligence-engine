"""
Canoe / paddling-specific metric calculators.

- TorsoRotationCalculator: peak trunk rotation in the XY plane
  (angle between shoulder line and hip line).
- ShoulderMobilityCalculator: peak arm elevation angle relative
  to torso.
- StrokeSymmetryCalculator: left-right symmetry ratio of elbow
  elevation during paddling strokes.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

_MIN_VALID_FRAMES = 10


def _midpoint(arr: np.ndarray, idx_a: int, idx_b: int) -> np.ndarray:
    """Return (N, 3) midpoint of two landmarks."""
    return (arr[:, idx_a, :3] + arr[:, idx_b, :3]) / 2.0


def _line_angle_xy(
    arr: np.ndarray, idx_a: int, idx_b: int
) -> np.ndarray:
    """Angle of the line from idx_a to idx_b in the XY plane (radians, N,)."""
    line = arr[:, idx_b, :2] - arr[:, idx_a, :2]
    return np.arctan2(line[:, 1], line[:, 0])


class TorsoRotationCalculator(MetricCalculator):
    """Peak rotation between shoulder line and hip line in XY plane.

    Uses atan2 of the cross and dot product between the two line
    vectors to produce a signed angle, then takes the peak absolute
    value.
    """

    METRIC_ID = "torso_rotation"
    UNIT = "deg"
    VALID_RANGE = (0.0, 90.0)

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

        # Shoulder line (11→12), hip line (23→24)
        shoulder_vec_xy = (
            skeleton_3d[:, 12, :2] - skeleton_3d[:, 11, :2]
        ).astype(np.float64)  # (N, 2)
        hip_vec_xy = (
            skeleton_3d[:, 24, :2] - skeleton_3d[:, 23, :2]
        ).astype(np.float64)  # (N, 2)

        # Drop NaN frames
        nan_mask = (
            np.any(np.isnan(shoulder_vec_xy), axis=1)
            | np.any(np.isnan(hip_vec_xy), axis=1)
        )
        valid_mask = ~nan_mask
        valid_frames = np.where(valid_mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        s = shoulder_vec_xy[valid_mask]
        h = hip_vec_xy[valid_mask]

        # Cross product (scalar in 2D: x1*y2 - y1*x2)
        cross = s[:, 0] * h[:, 1] - s[:, 1] * h[:, 0]
        dot = s[:, 0] * h[:, 0] + s[:, 1] * h[:, 1]
        angles = np.degrees(np.arctan2(cross, dot))

        peak = float(np.max(np.abs(angles)))

        if peak < self.VALID_RANGE[0] or peak > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, peak, self.UNIT, "OUT_OF_RANGE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )
        return MetricResult(
            self.METRIC_ID, peak, self.UNIT, "OK",
            (int(valid_frames[0]), int(valid_frames[-1]))
        )


class ShoulderMobilityCalculator(MetricCalculator):
    """Peak arm elevation angle relative to the torso vector.

    Arm vector: shoulder(11/12) → elbow(13/14)
    Torso vector: mid-hip → mid-shoulder

    Returns the peak angle across all frames.
    """

    METRIC_ID = "shoulder_mobility"
    UNIT = "deg"
    VALID_RANGE = (0.0, 180.0)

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

        # Torso vector: mid-hip → mid-shoulder
        mid_shoulder = _midpoint(skeleton_3d, 11, 12).astype(np.float64)
        mid_hip = _midpoint(skeleton_3d, 23, 24).astype(np.float64)
        torso_vec = mid_shoulder - mid_hip  # (N, 3)

        # Upper arm vectors
        left_arm = (
            skeleton_3d[:, 13, :3] - skeleton_3d[:, 11, :3]
        ).astype(np.float64)
        right_arm = (
            skeleton_3d[:, 14, :3] - skeleton_3d[:, 12, :3]
        ).astype(np.float64)

        # Mask NaN
        nan_mask = (
            np.any(np.isnan(torso_vec), axis=1)
            | np.any(np.isnan(left_arm), axis=1)
            | np.any(np.isnan(right_arm), axis=1)
        )
        valid_mask = ~nan_mask
        valid_frames = np.where(valid_mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        torso = torso_vec[valid_mask]
        left_a = left_arm[valid_mask]
        right_a = right_arm[valid_mask]

        def _angle(v1: np.ndarray, v2: np.ndarray) -> np.ndarray:
            dot = np.einsum("ij,ij->i", v1, v2)
            norm = np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1)
            return np.degrees(np.arccos(np.clip(dot / (norm + 1e-9), -1.0, 1.0)))

        left_angles = _angle(left_a, torso)
        right_angles = _angle(right_a, torso)

        peak = float(max(np.max(left_angles), np.max(right_angles)))

        if peak < self.VALID_RANGE[0] or peak > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, peak, self.UNIT, "OUT_OF_RANGE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )
        return MetricResult(
            self.METRIC_ID, peak, self.UNIT, "OK",
            (int(valid_frames[0]), int(valid_frames[-1]))
        )


class StrokeSymmetryCalculator(MetricCalculator):
    """Left-right symmetry ratio of elbow elevation during strokes.

    Detects stroke cycles from elbow Z (vertical) position peaks,
    then computes:
        ratio = min(left_peak, right_peak) / max(left_peak, right_peak)

    1.0 = perfect symmetry.
    """

    METRIC_ID = "stroke_symmetry"
    UNIT = "ratio"
    VALID_RANGE = (0.0, 1.0)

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

        left_elbow_z = skeleton_3d[:, 13, 2].astype(np.float64)
        right_elbow_z = skeleton_3d[:, 14, 2].astype(np.float64)

        # Drop NaN
        nan_mask = np.isnan(left_elbow_z) | np.isnan(right_elbow_z)
        valid_mask = ~nan_mask
        valid_frames = np.where(valid_mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        left_z = left_elbow_z[valid_mask]
        right_z = right_elbow_z[valid_mask]

        # Use peak elbow Z as stroke indicators
        left_peak = float(np.max(left_z))
        right_peak = float(np.max(right_z))

        if left_peak + right_peak < 1e-9:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )

        ratio = min(left_peak, right_peak) / max(left_peak, right_peak)

        if ratio < self.VALID_RANGE[0] or ratio > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, ratio, self.UNIT, "OUT_OF_RANGE",
                (int(valid_frames[0]), int(valid_frames[-1]))
            )
        return MetricResult(
            self.METRIC_ID, ratio, self.UNIT, "OK",
            (int(valid_frames[0]), int(valid_frames[-1]))
        )
