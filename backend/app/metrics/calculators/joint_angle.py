"""
Joint-angle calculators: Knee, Hip, Trunk.

All angles are in degrees.  Landmark indices follow the MediaPipe
Pose 33-point topology.

Visibility guard: any landmark with visibility < 0.5 is ignored for
that frame → the frame is dropped from the computation.  If fewer
than 10 valid frames remain, the result is DATA_NOT_AVAILABLE.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

# ── helpers ──────────────────────────────────────────────────────────

_MIN_VALID_FRAMES = 10
_VISIBILITY_THRESHOLD = 0.5


def _angle_between(v1: np.ndarray, v2: np.ndarray) -> np.ndarray:
    """Angle in degrees between two vector arrays (N, 3).

    Returns
    -------
    np.ndarray (N,)  -- angle per frame in [0, 180].
    """
    dot = np.einsum("ij,ij->i", v1, v2)
    norm_prod = np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1)
    # guard against division by zero
    cos_theta = np.clip(dot / (norm_prod + 1e-9), -1.0, 1.0)
    return np.degrees(np.arccos(cos_theta))


def _visible_mask(
    skeleton: np.ndarray, *landmark_indices: int
) -> np.ndarray:
    """Boolean mask (N_frames,) where all listed landmarks are visible.

    Expects skeleton shape (N, 33, 3) or (N, 33, 4) (x, y, z[, visibility]).
    When no visibility channel is present, all frames are treated as visible.
    """
    N = skeleton.shape[0]
    mask = np.ones(N, dtype=bool)
    has_visibility = skeleton.shape[2] > 3
    for idx in landmark_indices:
        if idx >= skeleton.shape[1]:
            return np.zeros(N, dtype=bool)
        if has_visibility:
            mask &= skeleton[:, idx, 3] >= _VISIBILITY_THRESHOLD
    return mask


def _xyz(skeleton: np.ndarray, idx: int) -> np.ndarray:
    """Return (N, 3) array of x,y,z for landmark *idx*."""
    return skeleton[:, idx, :3].astype(np.float64)


# ── Knee Angle ───────────────────────────────────────────────────────

class KneeAngleCalculator(MetricCalculator):
    """Flexion angle at the knee joint.

    Left:  hip(23) – knee(25) – ankle(27)
    Right: hip(24) – knee(26) – ankle(28)

    The angle is the interior angle between the thigh and shank vectors.
    """

    METRIC_ID_LEFT = "knee_angle_left"
    METRIC_ID_RIGHT = "knee_angle_right"
    UNIT = "deg"
    VALID_RANGE = (0.0, 180.0)

    def __init__(self, side: str = "left"):
        """
        Parameters
        ----------
        side : "left" | "right"
        """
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
            return MetricResult(self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0))

        hip_idx = 23 if self.side == "left" else 24
        knee_idx = 25 if self.side == "left" else 26
        ankle_idx = 27 if self.side == "left" else 28

        mask = _visible_mask(skeleton_3d, hip_idx, knee_idx, ankle_idx)
        valid_frames = np.where(mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0))

        hip = _xyz(skeleton_3d, hip_idx)[mask]
        knee = _xyz(skeleton_3d, knee_idx)[mask]
        ankle = _xyz(skeleton_3d, ankle_idx)[mask]

        thigh_vec = hip - knee  # points from knee toward hip
        shank_vec = ankle - knee  # points from knee toward ankle
        angles = _angle_between(thigh_vec, shank_vec)

        mean_angle = float(np.mean(angles))
        if mean_angle < self.VALID_RANGE[0] or mean_angle > self.VALID_RANGE[1]:
            return MetricResult(self.metric_id, mean_angle, self.UNIT, "OUT_OF_RANGE", (valid_frames[0], valid_frames[-1]))
        return MetricResult(self.metric_id, mean_angle, self.UNIT, "OK", (valid_frames[0], valid_frames[-1]))


# ── Hip Angle ────────────────────────────────────────────────────────

class HipAngleCalculator(MetricCalculator):
    """Flexion angle at the hip joint.

    Left:  shoulder(11) – hip(23) – knee(25)
    Right: shoulder(12) – hip(24) – knee(26)
    """

    METRIC_ID_LEFT = "hip_angle_left"
    METRIC_ID_RIGHT = "hip_angle_right"
    UNIT = "deg"
    VALID_RANGE = (0.0, 180.0)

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
            return MetricResult(self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0))

        shoulder_idx = 11 if self.side == "left" else 12
        hip_idx = 23 if self.side == "left" else 24
        knee_idx = 25 if self.side == "left" else 26

        mask = _visible_mask(skeleton_3d, shoulder_idx, hip_idx, knee_idx)
        valid_frames = np.where(mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(self.metric_id, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0))

        shoulder = _xyz(skeleton_3d, shoulder_idx)[mask]
        hip = _xyz(skeleton_3d, hip_idx)[mask]
        knee = _xyz(skeleton_3d, knee_idx)[mask]

        trunk_vec = shoulder - hip  # from hip toward shoulder
        thigh_vec = knee - hip  # from hip toward knee
        angles = _angle_between(trunk_vec, thigh_vec)

        mean_angle = float(np.mean(angles))
        if mean_angle < self.VALID_RANGE[0] or mean_angle > self.VALID_RANGE[1]:
            return MetricResult(self.metric_id, mean_angle, self.UNIT, "OUT_OF_RANGE", (valid_frames[0], valid_frames[-1]))
        return MetricResult(self.metric_id, mean_angle, self.UNIT, "OK", (valid_frames[0], valid_frames[-1]))


# ── Trunk Angle ──────────────────────────────────────────────────────

class TrunkAngleCalculator(MetricCalculator):
    """Angle of the spine (mid-shoulder → mid-hip) from vertical.

    Uses the midpoint of landmarks 11/12 and 23/24.
    0° = perfectly upright, 90° = horizontal.
    """

    METRIC_ID = "trunk_angle"
    UNIT = "deg"
    VALID_RANGE = (0.0, 90.0)
    # MediaPipe normalized image coordinates have Y increasing downward, so
    # "up" (an upright spine) points in the -Y direction, not +Z. This is the
    # default for the 2D single-camera pipeline; the 3D triangulated pipeline
    # passes a different vertical_axis (see __init__).
    VERTICAL = np.array([0.0, -1.0, 0.0])

    def __init__(self, vertical_axis: tuple[float, float, float] | None = None):
        """
        Parameters
        ----------
        vertical_axis : optional (x, y, z) unit vector pointing "up" in the
            skeleton's coordinate frame. Defaults to the 2D image-coordinate
            convention (`VERTICAL`, i.e. -Y). The 3D triangulated pipeline's
            world frame is the ChArUco board's frame with the board flat on
            the ground, so "up" is +Z there.
        """
        self.vertical = (
            np.asarray(vertical_axis, dtype=np.float64)
            if vertical_axis is not None
            else self.VERTICAL
        )

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        if skeleton_3d is None or skeleton_3d.size == 0:
            return MetricResult(self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0))

        mask = _visible_mask(skeleton_3d, 11, 12, 23, 24)
        valid_frames = np.where(mask)[0]
        if len(valid_frames) < _MIN_VALID_FRAMES:
            return MetricResult(self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0))

        mid_shoulder = (_xyz(skeleton_3d, 11) + _xyz(skeleton_3d, 12)) / 2.0
        mid_hip = (_xyz(skeleton_3d, 23) + _xyz(skeleton_3d, 24)) / 2.0
        spine_vec = mid_shoulder[mask] - mid_hip[mask]

        vertical = np.tile(self.vertical, (spine_vec.shape[0], 1))
        angles = _angle_between(spine_vec, vertical)

        mean_angle = float(np.mean(angles))
        if mean_angle < self.VALID_RANGE[0] or mean_angle > self.VALID_RANGE[1]:
            return MetricResult(self.METRIC_ID, mean_angle, self.UNIT, "OUT_OF_RANGE", (valid_frames[0], valid_frames[-1]))
        return MetricResult(self.METRIC_ID, mean_angle, self.UNIT, "OK", (valid_frames[0], valid_frames[-1]))
