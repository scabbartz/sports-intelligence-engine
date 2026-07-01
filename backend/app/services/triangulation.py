"""
Shared 3D triangulation + post-processing helpers for the multi-camera
FreeMoCap pipeline.

freemocap/aniposelib imports are kept lazy (inside functions) since importing
``freemocap`` triggers ``skellycam``'s logging setup as a side effect.
"""
import logging

import numpy as np
from scipy import signal

logger = logging.getLogger(__name__)

# MediaPipe Pose landmark count.
EXPECTED_KEYPOINTS = 33


def load_camera_group(toml_path: str):
    """Load an ``aniposelib.cameras.CameraGroup`` from a calibration.toml file."""
    from aniposelib.cameras import CameraGroup

    return CameraGroup.load(toml_path)


def triangulate_skeleton(camera_group, points_2d_px: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Triangulate per-camera 2D pixel landmarks into 3D points.

    Args:
        camera_group: an ``aniposelib.cameras.CameraGroup``.
        points_2d_px: ``(num_cameras, num_frames, num_points, 2)`` pixel
            coordinates. Use ``NaN`` where a landmark wasn't detected by a
            given camera/frame.

    Returns:
        ``(spatial_xyz, reprojection_error)`` shaped
        ``(num_frames, num_points, 3)`` and ``(num_frames, num_points)``,
        in the same units as the calibration's translation vectors (meters,
        since the ChArUco board is defined in meters).

    This reimplements the core of freemocap's ``triangulate_3d_data`` rather
    than calling it directly: that wrapper unconditionally passes
    ``kill_event=...`` to ``CameraGroup.triangulate``, but the installed
    aniposelib's ``triangulate`` doesn't accept that kwarg and raises
    ``TypeError``.
    """
    num_cameras, num_frames, num_points, _ = points_2d_px.shape
    data2d_flat = points_2d_px.reshape(num_cameras, -1, 2)

    data3d_flat = camera_group.triangulate(data2d_flat, progress=False)
    spatial_xyz = data3d_flat.reshape(num_frames, num_points, 3)

    reprojection_error = camera_group.reprojection_error(
        data3d_flat, data2d_flat, mean=True
    ).reshape(num_frames, num_points)

    return spatial_xyz, reprojection_error


def postprocess_skeleton(
    skeleton_3d: np.ndarray,
    fps: float,
    cutoff_hz: float = 6.0,
    order: int = 4,
) -> np.ndarray:
    """Interpolate NaN gaps and apply a zero-phase Butterworth low-pass filter.

    Lightweight stand-in for freemocap's ``post_process_data``, whose
    required ``RecordingProcessingParameterModel`` parameter class isn't
    available in the installed package.
    """
    num_frames = skeleton_3d.shape[0]
    out = skeleton_3d.astype(np.float64, copy=True)

    if num_frames < 2:
        return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0)

    frame_indices = np.arange(num_frames)

    for kp in range(out.shape[1]):
        for axis in range(out.shape[2]):
            series = out[:, kp, axis]
            valid = ~np.isnan(series)
            if valid.sum() < 2:
                out[:, kp, axis] = 0.0
                continue
            if not valid.all():
                series = np.interp(frame_indices, frame_indices[valid], series[valid])
                out[:, kp, axis] = series

    nyquist = fps / 2.0
    normalized_cutoff = min(cutoff_hz / nyquist, 0.99)
    # filtfilt's default padlen is 3 * max(len(a), len(b)) == 3 * (order + 1)
    # for a Butterworth filter; below that it raises ValueError.
    if num_frames > 3 * (order + 1):
        b, a = signal.butter(order, normalized_cutoff, btype="low")
        for kp in range(out.shape[1]):
            for axis in range(out.shape[2]):
                out[:, kp, axis] = signal.filtfilt(b, a, out[:, kp, axis])

    return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0)


def validate_skeleton_array(
    arr: np.ndarray, expected_keypoints: int = EXPECTED_KEYPOINTS
) -> tuple[bool, str]:
    """Validate a skeleton array has no NaN/Inf and the expected shape."""
    if arr is None:
        return False, "Array is None"

    if not isinstance(arr, np.ndarray):
        return False, f"Expected numpy array, got {type(arr)}"

    if arr.ndim != 3:
        return False, f"Expected 3D array (frames, keypoints, 3), got shape {arr.shape}"

    if arr.shape[2] != 3:
        return False, f"Expected last dimension to be 3 (x, y, z), got {arr.shape[2]}"

    if arr.shape[1] != expected_keypoints:
        return False, (
            f"Expected {expected_keypoints} keypoints per frame, got {arr.shape[1]}"
        )

    if not np.isfinite(arr).all():
        nan_count = np.isnan(arr).sum()
        inf_count = np.isinf(arr).sum()
        return False, f"Array contains {nan_count} NaN and {inf_count} Inf values"

    return True, "OK"
