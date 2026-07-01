"""
ChArUco board definition and per-camera calibration helpers.

- ``get_charuco_board()`` builds the shared board used both for the
  printable PDF (board-generation endpoint) and for live detection during
  capture.
- ``CharucoCollector`` accumulates one camera's intrinsic-calibration
  detections and reports coverage until ``calibrateCameraCharuco`` can run.
- Module-level registries (``_collectors``, ``_extrinsic_buffers``) hold
  per-camera state for the lifetime of a capture session — single-process,
  same in-memory pattern as ``session_hub``.
"""
import json
import logging
import os
from datetime import datetime, timezone
from uuid import UUID

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# ── Shared board definition ─────────────────────────────────────────────
# 7x5 squares, 25mm squares / 17.5mm markers, DICT_5X5_250. Chosen so the
# printed board (see session_controls' board-generation endpoint) fits an
# A4 page at 100% scale with room for a caption.
CHARUCO_SQUARES_X = 7
CHARUCO_SQUARES_Y = 5
CHARUCO_SQUARE_LENGTH_M = 0.025
CHARUCO_MARKER_LENGTH_M = 0.0175
CHARUCO_DICTIONARY = cv2.aruco.DICT_5X5_250

_COVERAGE_GRID = 4  # NxN grid of cells used to measure detection spread
MIN_DETECTIONS = 30
MIN_COVERAGE_PCT = 70.0


def get_charuco_board() -> cv2.aruco.CharucoBoard:
    dictionary = cv2.aruco.getPredefinedDictionary(CHARUCO_DICTIONARY)
    return cv2.aruco.CharucoBoard(
        (CHARUCO_SQUARES_X, CHARUCO_SQUARES_Y),
        CHARUCO_SQUARE_LENGTH_M,
        CHARUCO_MARKER_LENGTH_M,
        dictionary,
    )


_BOARD = get_charuco_board()

# Subpixel corner refinement + relaxed thresholding improves detection
# under varied lighting and at different viewing angles.
_aruco_params = cv2.aruco.DetectorParameters()
_aruco_params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
_aruco_params.adaptiveThreshWinSizeMin = 3
_aruco_params.adaptiveThreshWinSizeMax = 23
_aruco_params.adaptiveThreshWinSizeStep = 4
_aruco_params.minMarkerPerimeterRate = 0.02
_DETECTOR = cv2.aruco.CharucoDetector(_BOARD, cv2.aruco.CharucoParameters(), _aruco_params)


def _to_gray(frame: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame


class CharucoCollector:
    """Accumulates ChArUco detections for one camera's intrinsic calibration."""

    def __init__(self) -> None:
        self._all_corners: list[np.ndarray] = []
        self._all_ids: list[np.ndarray] = []
        self._image_size: tuple[int, int] | None = None
        self._covered_cells: set[tuple[int, int]] = set()
        self._frames_processed: int = 0
        self._board_detected_last: bool = False

    def add_frame(self, frame: np.ndarray) -> dict:
        """Detect the board in `frame`; returns this collector's status dict."""
        gray = _to_gray(frame)
        h, w = gray.shape[:2]
        self._image_size = (w, h)
        self._frames_processed += 1

        charuco_corners, charuco_ids, _marker_corners, _marker_ids = _DETECTOR.detectBoard(gray)

        if charuco_corners is not None and len(charuco_corners) >= 4:
            self._all_corners.append(charuco_corners)
            self._all_ids.append(charuco_ids)
            self._board_detected_last = True

            for corner in charuco_corners.reshape(-1, 2):
                cell_x = min(int(corner[0] / w * _COVERAGE_GRID), _COVERAGE_GRID - 1)
                cell_y = min(int(corner[1] / h * _COVERAGE_GRID), _COVERAGE_GRID - 1)
                self._covered_cells.add((cell_x, cell_y))
        else:
            self._board_detected_last = False

        return self.status()

    def status(self) -> dict:
        coverage_pct = 100.0 * len(self._covered_cells) / (_COVERAGE_GRID * _COVERAGE_GRID)
        return {
            "detections": len(self._all_corners),
            "coverage_pct": round(coverage_pct, 1),
            "frames_processed": self._frames_processed,
            "board_visible": self._board_detected_last,
        }

    def is_sufficient(self) -> bool:
        s = self.status()
        return s["detections"] >= MIN_DETECTIONS and s["coverage_pct"] >= MIN_COVERAGE_PCT

    def calibrate(self) -> dict:
        """Run calibrateCameraCharuco over accumulated detections."""
        if self._image_size is None or not self._all_corners:
            raise ValueError("No detections accumulated; cannot calibrate")

        ret, camera_matrix, dist_coeffs, _rvecs, _tvecs = cv2.aruco.calibrateCameraCharuco(
            self._all_corners, self._all_ids, _BOARD, self._image_size, None, None
        )
        return {
            "camera_matrix": camera_matrix.tolist(),
            "dist_coeffs": dist_coeffs.flatten().tolist(),
            "image_size": list(self._image_size),
            "reproj_error": float(ret),
        }


# ── Per-camera intrinsic collector registry ─────────────────────────────

_collectors: dict[UUID, CharucoCollector] = {}


def reset_collector(camera_id: UUID) -> None:
    _collectors[camera_id] = CharucoCollector()


def pop_collector(camera_id: UUID) -> None:
    _collectors.pop(camera_id, None)


def add_intrinsic_frame(camera_id: UUID, frame: np.ndarray) -> dict:
    collector = _collectors.setdefault(camera_id, CharucoCollector())
    return collector.add_frame(frame)


def is_sufficient(camera_id: UUID) -> bool:
    collector = _collectors.get(camera_id)
    return collector is not None and collector.is_sufficient()


def calibrate(camera_id: UUID) -> dict:
    collector = _collectors[camera_id]
    return collector.calibrate()


# ── Extrinsic detection buffering ───────────────────────────────────────
# During the extrinsic-calibration window, every camera buffers its raw
# ChArUco detections (with timestamps) so Phase 5's solver can later match
# simultaneous board sightings across cameras and build calibration.toml.

_extrinsic_buffers: dict[UUID, list[dict]] = {}


def reset_extrinsic_buffer(camera_id: UUID) -> None:
    _extrinsic_buffers[camera_id] = []


def add_extrinsic_frame(camera_id: UUID, frame: np.ndarray) -> tuple[int, bool]:
    """Detect the board in `frame`; append to camera's extrinsic buffer if found.

    Returns (buffer_length, board_detected_this_frame).
    """
    buffer = _extrinsic_buffers.setdefault(camera_id, [])
    gray = _to_gray(frame)
    charuco_corners, charuco_ids, _mc, _mi = _DETECTOR.detectBoard(gray)
    if charuco_corners is not None and len(charuco_corners) >= 4:
        buffer.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "charuco_corners": charuco_corners.reshape(-1, 2).tolist(),
            "charuco_ids": charuco_ids.flatten().tolist(),
        })
        return len(buffer), True
    return len(buffer), False


def save_extrinsic_buffer(session_id: UUID, camera_id: UUID, position: str, storage_path: str) -> str:
    """Persist this camera's buffered extrinsic detections to disk and clear it."""
    buffer = _extrinsic_buffers.pop(camera_id, [])
    session_dir = os.path.join(storage_path, str(session_id), "calibration_frames")
    os.makedirs(session_dir, exist_ok=True)
    out_path = os.path.join(session_dir, f"camera_{position}_extrinsic.json")
    with open(out_path, "w") as f:
        json.dump({"camera_id": str(camera_id), "position": position, "detections": buffer}, f)
    return out_path
