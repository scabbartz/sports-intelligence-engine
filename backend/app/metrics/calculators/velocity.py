"""
Centre-of-Mass Velocity Calculator.

Uses COG data (loaded via _load_cog_data) to compute instantaneous
velocity via finite differences, then applies a 4th-order low-pass
Butterworth filter with a 6 Hz cutoff.  Returns the peak speed.
"""

import numpy as np
from scipy.signal import butter, sosfiltfilt
from app.metrics.base import MetricCalculator, MetricResult

_MIN_VALID_FRAMES = 10


class CentreOfMassVelocityCalculator(MetricCalculator):
    """Peak speed of the centre of mass in m/s.

    Steps
    ----
    1. Load COG data (N, 3) in mm.
    2. Compute Euclidean distance between successive frames → mm/frame.
    3. Convert to m/s using fps.
    4. Apply 4th-order Butterworth low-pass @ 6 Hz.
    5. Return peak speed.
    """

    METRIC_ID = "peak_velocity"
    UNIT = "m/s"
    VALID_RANGE = (0.0, 15.0)
    _CUTOFF_HZ = 6.0
    _ORDER = 4

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        cog = self._load_cog_data(session_id)
        if cog is None or fps <= 0:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, 0)
            )

        N = cog.shape[0]
        if N < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        cog = cog.astype(np.float64)

        if np.any(np.isnan(cog)):
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        # Instantaneous displacement (mm)
        displacement = np.linalg.norm(np.diff(cog, axis=0), axis=1)  # (N-1,)

        # Convert to m/s
        speed_raw = displacement / 1000.0 * fps  # (N-1,)

        if N - 1 < _MIN_VALID_FRAMES:
            return MetricResult(
                self.METRIC_ID, None, self.UNIT, "DATA_NOT_AVAILABLE", (0, N - 1)
            )

        # Butterworth filter
        nyquist = 0.5 * fps
        normal_cutoff = self._CUTOFF_HZ / nyquist
        if normal_cutoff >= 1.0:
            # Cutoff at or above Nyquist → skip filtering
            speed_filtered = speed_raw
        else:
            sos = butter(self._ORDER, normal_cutoff, btype="low", output="sos")
            speed_filtered = sosfiltfilt(sos, speed_raw)

        peak_speed = float(np.max(speed_filtered))

        if peak_speed < self.VALID_RANGE[0] or peak_speed > self.VALID_RANGE[1]:
            return MetricResult(
                self.METRIC_ID, peak_speed, self.UNIT, "OUT_OF_RANGE", (0, N - 1)
            )
        return MetricResult(
            self.METRIC_ID, peak_speed, self.UNIT, "OK", (0, N - 1)
        )
