"""
Shared MediaPipe pose-processing helpers.

Extracted from app.api.streaming so both the single-camera WS endpoint
(`/ws/session/{session_id}/stream`) and the remote multi-camera capture
endpoint (`/ws/capture/{camera_id}`) run identical pose detection, joint-angle
computation, and skeleton-overlay drawing.
"""
import base64
import logging
import threading

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# ── Lazy-loaded MediaPipe globals ─────────────────────────────────────

_mp_pose_landmarker = None   # PoseLandmarker instance or False if unavailable

# A single PoseLandmarker (IMAGE running-mode) is shared across all capture
# loops.  MediaPipe's detect() is NOT safe to call concurrently on the same
# instance — two threads calling it at once block each other indefinitely,
# which is why a second camera's frames never appeared.  Serialise detect()
# (and one-time init) behind these locks.
_detect_lock = threading.Lock()
_init_lock = threading.Lock()


def _init_mediapipe():
    """Initialise MediaPipe PoseLandmarker. Returns landmarker or False."""
    global _mp_pose_landmarker
    if _mp_pose_landmarker is not None:
        return _mp_pose_landmarker

    with _init_lock:
        if _mp_pose_landmarker is not None:
            return _mp_pose_landmarker
        return _load_mediapipe()


def _load_mediapipe():
    global _mp_pose_landmarker
    try:
        import os
        from mediapipe.tasks.python.vision import PoseLandmarker, PoseLandmarkerOptions
        from mediapipe.tasks.python.core.base_options import BaseOptions
        import mediapipe as mp

        model_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "pose_landmarker_lite.task"
        )
        if not os.path.exists(model_path):
            alt = os.path.join(os.getcwd(), "pose_landmarker_lite.task")
            if os.path.exists(alt):
                model_path = alt
            else:
                raise FileNotFoundError(
                    f"Pose landmarker model not found at {model_path} or {alt}"
                )

        options = PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_path),
            running_mode=mp.tasks.vision.RunningMode.IMAGE,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        _mp_pose_landmarker = PoseLandmarker.create_from_options(options)
        logger.info("MediaPipe PoseLandmarker loaded (Tasks API)")
    except Exception as e:
        logger.warning("MediaPipe PoseLandmarker unavailable (%s)", e)
        _mp_pose_landmarker = False
    return _mp_pose_landmarker


# ── Joint-angle helpers ───────────────────────────────────────────────

def _angle_between(v1: np.ndarray, v2: np.ndarray) -> float:
    """Angle in degrees between two 3-D vectors."""
    dot = np.dot(v1, v2)
    norm_prod = np.linalg.norm(v1) * np.linalg.norm(v2)
    cos_theta = np.clip(dot / (norm_prod + 1e-9), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos_theta)))


def _compute_joint_angles_from_array(pts: np.ndarray) -> dict[str, float]:
    """Compute knee, hip and trunk angles from 33×3 numpy array."""
    metrics: dict[str, float] = {}

    thigh_l = pts[23] - pts[25]
    shank_l = pts[27] - pts[25]
    metrics["knee_angle_left"] = round(_angle_between(thigh_l, shank_l), 1)

    thigh_r = pts[24] - pts[26]
    shank_r = pts[28] - pts[26]
    metrics["knee_angle_right"] = round(_angle_between(thigh_r, shank_r), 1)

    trunk_l = pts[11] - pts[23]
    thigh_l2 = pts[25] - pts[23]
    metrics["hip_angle_left"] = round(_angle_between(trunk_l, thigh_l2), 1)

    trunk_r = pts[12] - pts[24]
    thigh_r2 = pts[26] - pts[24]
    metrics["hip_angle_right"] = round(_angle_between(trunk_r, thigh_r2), 1)

    mid_shoulder = (pts[11] + pts[12]) / 2.0
    mid_hip = (pts[23] + pts[24]) / 2.0
    spine = mid_shoulder - mid_hip
    # MediaPipe normalized image coordinates have Y increasing downward, so
    # "up" (an upright spine) points in the -Y direction, not +Z.
    vertical = np.array([0.0, -1.0, 0.0], dtype=np.float64)
    metrics["trunk_angle"] = round(_angle_between(spine, vertical), 1)

    return metrics


# ── Pose connections for manual skeleton drawing ──────────────────────

POSE_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 7), (0, 4), (4, 5), (5, 6), (6, 8),
    (9, 10), (11, 12),
    (11, 13), (13, 15), (15, 17), (15, 19), (15, 21),
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22),
    (11, 23), (12, 24), (23, 24),
    (23, 25), (25, 27), (27, 29), (27, 31),
    (24, 26), (26, 28), (28, 30), (28, 32),
]


def _draw_skeleton(frame: np.ndarray, landmarks: list[list[float]], w: int, h: int):
    """Draw MediaPipe skeleton on frame from landmark list [x, y, z, vis]."""
    pts = {}
    for i, lm in enumerate(landmarks):
        if lm[3] < 0.5:
            continue
        pts[i] = (int(lm[0] * w), int(lm[1] * h))

    for a, b in POSE_CONNECTIONS:
        if a in pts and b in pts:
            cv2.line(frame, pts[a], pts[b], (0, 255, 0), 2)

    for pt in pts.values():
        cv2.circle(frame, pt, 4, (0, 200, 80), -1)


# ── CPU-bound frame processing ────────────────────────────────────────

def _process_frame(
    frame: np.ndarray,
    landmarker,
) -> tuple[str, list[list[float]], dict[str, float]]:
    """Run MediaPipe PoseLandmarker on a BGR frame, draw skeleton, encode JPEG.

    Returns (base64_jpeg, landmarks_array, metrics_dict).
    If landmarker is False/None, returns raw frame without pose.
    """
    landmarks_array: list[list[float]] = []
    metrics: dict[str, float] = {}
    h, w = frame.shape[:2]

    if landmarker and landmarker is not False:
        import mediapipe as mp
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        # Serialise: concurrent detect() on the shared instance deadlocks.
        with _detect_lock:
            result = landmarker.detect(mp_image)

        if result.pose_landmarks and len(result.pose_landmarks) > 0:
            landmarks_raw = result.pose_landmarks[0]
            landmarks_array = [[lm.x, lm.y, lm.z, lm.visibility] for lm in landmarks_raw]

            # Compute joint angles from landmarks
            pts = np.array([[lm.x, lm.y, lm.z] for lm in landmarks_raw], dtype=np.float64)
            metrics = _compute_joint_angles_from_array(pts)

            # Draw skeleton manually
            _draw_skeleton(frame, landmarks_array, w, h)

    _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    frame_b64 = base64.b64encode(buffer).decode("utf-8")

    return frame_b64, landmarks_array, metrics
