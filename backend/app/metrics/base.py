"""
MetricCalculator base class and MetricResult dataclass.

Every calculator returns a MetricResult with a status flag
so the pipeline can handle missing data or out-of-range values
without crashing.
"""

import os
import numpy as np
from dataclasses import dataclass
from typing import Optional

from app.core.config import settings


@dataclass
class MetricResult:
    """Standardised output envelope from any metric calculator.

    Attributes
    ----------
    metric_id : str
        Matches a row in metric_registry.metric_id so the pipeline
        can validate against valid_range_min / valid_range_max.
    value : Optional[float]
        Computed metric value.  None when status != "OK".
    unit : str
        SI unit label (e.g. "deg", "m", "m/s", "mm", "steps/s").
    status : str
        One of "OK", "DATA_NOT_AVAILABLE", or "OUT_OF_RANGE".
    frame_range : tuple[int, int]
        (start_frame, end_frame) used for the calculation.
    """

    metric_id: str
    value: Optional[float]
    unit: str
    status: str  # "OK" | "DATA_NOT_AVAILABLE" | "OUT_OF_RANGE"
    frame_range: tuple[int, int]


class MetricCalculator:
    """Base class for all metric calculators.

    Subclasses override ``calculate()`` and may use ``_load_cog_data()``
    for centre-of-gravity-dependent metrics.
    """

    def calculate(
        self, skeleton_3d: np.ndarray, fps: float, session_id: str
    ) -> MetricResult:
        """Compute a single metric from 3D skeleton data.

        Parameters
        ----------
        skeleton_3d : np.ndarray
            Shape (N_frames, N_landmarks, 3).  3D MediaPipe keypoints
            in millimetres (Z is vertical).
        fps : float
            Frames per second of the recording.
        session_id : str
            UUID of the assessment session (for loading auxiliary data).

        Returns
        -------
        MetricResult
        """
        raise NotImplementedError

    def _load_cog_data(self, session_id: str) -> Optional[np.ndarray]:
        """Load centre-of-gravity time series from local storage.

        Looks for ``{storage_path}/{session_id}/center_of_mass.npy``, a
        (N_frames, 3) array in millimetres produced during processing.

        Returns None when the data hasn't been computed yet.
        """
        npy_path = os.path.join(settings.storage_path, str(session_id), "center_of_mass.npy")
        if not os.path.exists(npy_path):
            return None

        try:
            return np.load(npy_path)
        except (OSError, ValueError):
            return None
