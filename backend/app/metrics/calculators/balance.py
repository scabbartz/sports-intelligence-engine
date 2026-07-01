"""
Balance metric calculators: Body Sway and COG Stability.

Both metrics require centre-of-gravity (COG) data.  The first
SETTLE_SECONDS of data are discarded to allow the athlete to
find their balance position.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

_SETTLE_SECONDS = 2.0
_MIN_VALID_FRAMES = 10


class BodySwayCalculator(MetricCalculator):
    """Lateral (X-axis) RMS deviation of the COG from its mean position.

    Metric reflects postural sway amplitude in the frontal plane.
    """

    METRIC_ID = "body_sway_lateral"
    UNIT = "mm"
    VALID_RANGE = (0.0, 200.0)

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        cog = self._load_cog_data(session_id)
        if cog is None:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        if fps <= 0:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        # Discard settle period
        settle_frames = int(_SETTLE_SECONDS * fps)
        if settle_frames >= cog.shape[0]:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, cog.shape[0] - 1)
            )

        cog = cog[settle_frames:]
        N = cog.shape[0]
        if N < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE",
                (settle_frames, settle_frames + N - 1)
            )

        x = cog[:, 0].astype(np.float64)
        if np.any(np.isnan(x)):
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE",
                (settle_frames, settle_frames + N - 1)
            )

        mean_x = np.mean(x)
        rms = float(np.sqrt(np.mean((x - mean_x) ** 2)))

        frame_range = (settle_frames, settle_frames + N - 1)
        if rms < self.VALID_RANGE[0] or rms > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, rms, self.UNIT, "OUT_OF_RANGE", frame_range
            )
        return MetricResult(self.METRIC_ID, rms, self.UNIT, "OK", frame_range)


class COGStabilityCalculator(MetricCalculator):
    """Sum of Euclidean distances between successive COG XY positions.

    Lower values indicate a more stable centre of gravity.
    """

    METRIC_ID = "cog_stability"
    UNIT = "mm"
    VALID_RANGE = (0.0, 200.0)

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        cog = self._load_cog_data(session_id)
        if cog is None:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        if fps <= 0:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        settle_frames = int(_SETTLE_SECONDS * fps)
        if settle_frames >= cog.shape[0]:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, cog.shape[0] - 1)
            )

        cog = cog[settle_frames:]
        N = cog.shape[0]
        if N < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE",
                (settle_frames, settle_frames + N - 1)
            )

        xy = cog[:, :2].astype(np.float64)
        if np.any(np.isnan(xy)):
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE",
                (settle_frames, settle_frames + N - 1)
            )

        # Euclidean distance between successive positions
        diffs = np.diff(xy, axis=0)
        total_displacement = float(np.sum(np.linalg.norm(diffs, axis=1)))

        frame_range = (settle_frames, settle_frames + N - 1)
        if total_displacement < self.VALID_RANGE[0] or total_displacement > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, total_displacement, self.UNIT, "OUT_OF_RANGE", frame_range
            )
        return MetricResult(self.METRIC_ID, total_displacement, self.UNIT, "OK", frame_range)
