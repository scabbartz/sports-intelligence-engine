"""
Jump Flight Time Calculator.

Detects takeoff and landing events from ankle Z-position and
computes flight time and jump height using projectile motion.
"""

import numpy as np
from app.metrics.base import MetricCalculator, MetricResult

_TAKEOFF_THRESHOLD_MM = 30.0  # ankle must rise this much above standing mean
_MIN_VALID_FRAMES = 10
_MIN_FLIGHT_FRAMES = 3  # at least 3 frames in the air


class JumpFlightTimeCalculator(MetricCalculator):
    """Estimates flight time and jump height from ankle kinematics.

    Flight time is derived from the frames where both ankles are
    above the standing mean by more than TAKEOFF_THRESHOLD_MM.

    Jump height is computed as:  h = (g * t_flight^2) / 8
    where g = 9.81 m/s².
    """

    METRIC_ID_FLIGHT_TIME = "flight_time"
    METRIC_ID_HEIGHT = "jump_height"
    UNIT_FLIGHT = "s"
    UNIT_HEIGHT = "m"
    VALID_RANGE_FLIGHT = (0.0, 3.0)
    VALID_RANGE_HEIGHT = (0.0, 1.5)
    G = 9.81

    def __init__(self, output: str = "flight_time"):
        """
        Parameters
        ----------
        output : "flight_time" | "height"
        """
        if output not in ("flight_time", "height"):
            raise ValueError("output must be 'flight_time' or 'height'")
        self.output = output
        if output == "flight_time":
            self.metric_id = self.METRIC_ID_FLIGHT_TIME
            self.unit = self.UNIT_FLIGHT
            self.valid_range = self.VALID_RANGE_FLIGHT
        else:
            self.metric_id = self.METRIC_ID_HEIGHT
            self.unit = self.UNIT_HEIGHT
            self.valid_range = self.VALID_RANGE_HEIGHT

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        if skeleton_3d is None or skeleton_3d.size == 0:
            return MetricResult(
                self.metric_id, None, self.unit, "DATA_NOT_AVAILABLE", (0, 0)
            )

        N = skeleton_3d.shape[0]
        if N < _MIN_VALID_FRAMES or fps <= 0:
            return MetricResult(
                self.metric_id, None, self.unit, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        # Ankle Z positions
        left_ankle_z = skeleton_3d[:, 27, 2].astype(np.float64)
        right_ankle_z = skeleton_3d[:, 28, 2].astype(np.float64)

        # Average of both ankles
        ankle_z = (left_ankle_z + right_ankle_z) / 2.0

        # Handle NaN
        nan_mask = np.isnan(ankle_z)
        valid_mask = ~nan_mask
        if np.sum(valid_mask) < _MIN_VALID_FRAMES:
            return MetricResult(
                self.metric_id, None, self.unit, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        ankle_z_valid = ankle_z[valid_mask]

        # Standing baseline: mean of lowest 30% of Z values (closest to ground)
        n_baseline = max(1, int(len(ankle_z_valid) * 0.3))
        sorted_z = np.sort(ankle_z_valid)
        baseline_z = float(np.mean(sorted_z[:n_baseline]))

        # Detect flight: ankle Z > baseline + threshold
        in_flight = ankle_z_valid > (baseline_z + _TAKEOFF_THRESHOLD_MM)

        # Find contiguous flight segments
        # Use diff to find transitions
        transitions = np.diff(np.concatenate(([0], in_flight.astype(int), [0])))
        takeoff_candidates = np.where(transitions == 1)[0]
        landing_candidates = np.where(transitions == -1)[0]

        if len(takeoff_candidates) == 0 or len(landing_candidates) == 0:
            return MetricResult(
                self.metric_id, None, self.unit, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        # Pair takeoffs with landings
        flight_times = []
        for to, la in zip(takeoff_candidates, landing_candidates):
            n_frames = la - to
            if n_frames >= _MIN_FLIGHT_FRAMES:
                flight_times.append(n_frames / fps)

        if not flight_times:
            return MetricResult(
                self.metric_id, None, self.unit, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        # Use the longest flight phase
        max_flight_time = float(np.max(flight_times))
        jump_height = (self.G * max_flight_time ** 2) / 8.0

        if self.output == "flight_time":
            value = max_flight_time
        else:
            value = jump_height

        if value < self.valid_range[0] or value > self.valid_range[1]:
            return MetricResult(
                self.metric_id, value, self.unit, "OUT_OF_RANGE",
                (int(takeoff_candidates[0]), int(landing_candidates[-1]))
            )
        return MetricResult(
            self.metric_id, value, self.unit, "OK",
            (int(takeoff_candidates[0]), int(landing_candidates[-1]))
        )
