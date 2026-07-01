"""
Gait metric calculators: heel-strike detection, stride length, cadence.

Uses scipy.signal.find_peaks on ankle Z coordinates to detect
heel-strike events (local minima in the vertical position).
"""

import numpy as np
from scipy.signal import find_peaks
from app.metrics.base import MetricCalculator, MetricResult

_MIN_VALID_FRAMES = 10


# ── Gait Event Detector (shared utility) ─────────────────────────────

class GaitEventDetector:
    """Detects heel-strike events from ankle Z-position minima.

    Parameters
    ----------
    distance : float
        Minimum vertical distance between peaks (in frames).
        Controls the minimum step duration.
    prominence : float
        Required prominence of a peak (in mm).
    """

    def __init__(self, distance: float = 5, prominence: float = 5.0):
        self.distance = distance
        self.prominence = prominence

    def detect(
        self, skeleton_3d: np.ndarray, fps: float
    ) -> dict[str, np.ndarray]:
        """Return heel-strike frame indices for each foot.

        Returns
        -------
        dict[str, np.ndarray]
            {"left": np.ndarray of frame indices, "right": ...}
        """
        if skeleton_3d is None or skeleton_3d.size == 0:
            return {"left": np.array([], dtype=int), "right": np.array([], dtype=int)}

        left_ankle_z = skeleton_3d[:, 27, 2].astype(np.float64)
        right_ankle_z = skeleton_3d[:, 28, 2].astype(np.float64)

        # Heel strike = local minimum in Z (closest to ground)
        # Invert signal so find_peaks finds the minima
        left_peaks, _ = find_peaks(
            -left_ankle_z, distance=self.distance, prominence=self.prominence
        )
        right_peaks, _ = find_peaks(
            -right_ankle_z, distance=self.distance, prominence=self.prominence
        )

        return {"left": left_peaks, "right": right_peaks}


# ── Stride Length ────────────────────────────────────────────────────

class StrideLengthCalculator(MetricCalculator):
    """Mean stride length from consecutive same-foot heel strikes.

    Stride length is the Euclidean distance in the XY plane between
    successive heel-strike positions of the same foot.
    Result is converted from mm to metres.
    """

    METRIC_ID = "stride_length"
    UNIT = "m"
    VALID_RANGE = (0.5, 3.5)
    _DETECTOR = GaitEventDetector()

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

        events = self._DETECTOR.detect(skeleton_3d, fps)
        all_strides = []

        for foot in ("left", "right"):
            peaks = events[foot]
            if len(peaks) < 2:
                continue
            for i in range(len(peaks) - 1):
                p0 = peaks[i]
                p1 = peaks[i + 1]
                pos0 = skeleton_3d[p0, (27 if foot == "left" else 28), :2].astype(np.float64)
                pos1 = skeleton_3d[p1, (27 if foot == "left" else 28), :2].astype(np.float64)
                if np.any(np.isnan(pos0)) or np.any(np.isnan(pos1)):
                    continue
                dist_mm = np.linalg.norm(pos1 - pos0)
                all_strides.append(dist_mm / 1000.0)  # mm → m

        if not all_strides:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        mean_stride = float(np.mean(all_strides))
        if mean_stride < self.VALID_RANGE[0] or mean_stride > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, mean_stride, self.UNIT, "OUT_OF_RANGE", (0, N - 1)
            )
        return MetricResult(
            self.METRIC_ID, mean_stride, self.UNIT, "OK", (0, N - 1)
        )


# ── Cadence ──────────────────────────────────────────────────────────

class CadenceCalculator(MetricCalculator):
    """Step cadence (steps per second).

    Uses total heel strikes detected across both feet, divided by
    the total duration of the recording.  Requires at least 4 steps.
    """

    METRIC_ID = "cadence"
    UNIT = "steps/s"
    VALID_RANGE = (1.0, 6.0)
    _MIN_STEPS = 4
    _DETECTOR = GaitEventDetector()

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        if skeleton_3d is None or skeleton_3d.size == 0 or fps <= 0:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        N = skeleton_3d.shape[0]
        if N < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        events = self._DETECTOR.detect(skeleton_3d, fps)
        total_steps = len(events["left"]) + len(events["right"])

        if total_steps < self._MIN_STEPS:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        duration_s = N / fps
        cadence = float(total_steps) / duration_s

        if cadence < self.VALID_RANGE[0] or cadence > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, cadence, self.UNIT, "OUT_OF_RANGE", (0, N - 1)
            )
        return MetricResult(
            self.METRIC_ID, cadence, self.UNIT, "OK", (0, N - 1)
        )
