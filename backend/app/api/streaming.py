"""
WebSocket camera stream with real-time MediaPipe pose detection and metrics.

Provides a WebSocket endpoint that opens a camera, runs MediaPipe Pose
on every frame, draws a skeleton overlay, and streams base64-encoded JPEG
frames together with 2D landmarks, joint-angle metrics, and FPS.
"""
import asyncio
import base64
import time
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import cv2
import numpy as np
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.db.session import async_session_factory
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.camera import Camera, LandmarkFrame
from app.core.config import settings
from app.services.pose_processing import (
    POSE_CONNECTIONS,
    _init_mediapipe,
    _process_frame,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Synthetic frame generator ─────────────────────────────────────────

def _generate_synthetic_frame(angle: float) -> tuple[str, list[list[float]], dict[str, float]]:
    """Generate synthetic test frame with simulated stick figure doing squats."""
    import math

    h, w = 480, 640
    frame = np.zeros((h, w, 3), dtype=np.uint8)

    squat_phase = math.sin(angle) * 0.5 + 0.5
    knee_angle = 170.0 - squat_phase * 90.0
    hip_angle = 170.0 - squat_phase * 60.0
    trunk_angle = squat_phase * 25.0

    cx, cy = w // 2, h // 4
    points = {
        0: (cx, cy - 180),
        11: (cx - 40, cy - 100), 12: (cx + 40, cy - 100),
        23: (cx - 30, int(cy + 40)), 24: (cx + 30, int(cy + 40)),
        25: (cx - 25, int(cy + 40 + squat_phase * 120)),
        26: (cx + 25, int(cy + 40 + squat_phase * 120)),
        27: (cx - 25, int(cy + 40 + squat_phase * 120 + 80)),
        28: (cx + 25, int(cy + 40 + squat_phase * 120 + 80)),
        13: (cx - 70, cy - 70), 14: (cx + 70, cy - 70),
        15: (cx - 90, cy - 40), 16: (cx + 90, cy - 40),
    }

    for a, b in POSE_CONNECTIONS:
        if a in points and b in points:
            cv2.line(frame, points[a], points[b], (0, 255, 100), 2)
    for pt in points.values():
        cv2.circle(frame, pt, 5, (0, 200, 80), -1)

    cv2.putText(frame, "SYNTHETIC STREAM — Camera not detected", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, (100, 100, 100), 1)
    cv2.putText(frame, f"Knee: {knee_angle:.0f}  Hip: {hip_angle:.0f}  Trunk: {trunk_angle:.0f}",
                (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (150, 150, 150), 1)

    _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    frame_b64 = base64.b64encode(buf).decode()

    landmarks = []
    for i in range(33):
        pt = points.get(i, (cx, cy))
        landmarks.append([pt[0] / w, pt[1] / h, 0.0, 1.0 if i in points else 0.0])

    metrics = {
        "knee_angle_left": round(knee_angle, 1),
        "knee_angle_right": round(knee_angle - 2.0, 1),
        "hip_angle_left": round(hip_angle, 1),
        "hip_angle_right": round(hip_angle - 1.0, 1),
        "trunk_angle": round(trunk_angle, 1),
    }
    return frame_b64, landmarks, metrics


# ── WebSocket endpoint ────────────────────────────────────────────────

@router.websocket("/ws/session/{session_id}/stream")
async def websocket_stream(
    websocket: WebSocket,
    session_id: UUID,
    camera_index: int = Query(default=-1),
):
    """Real-time camera stream with MediaPipe pose skeleton and metrics.

    Query params:
        camera_index:  which camera index to use (default -1 = auto-scan indices 0-5).
    """
    await websocket.accept()
    logger.info("WebSocket connected for session %s (camera_index=%d)", session_id, camera_index)

    cap = None
    landmarker = None
    recording_db = async_session_factory()
    recording_frame_counter = 0

    try:
        # ── 1. Verify session exists and has cameras configured ─────
        async with async_session_factory() as db:
            session = await db.get(AssessmentSession, session_id)
            if session is None:
                await websocket.send_json({"error": f"Session {session_id} not found"})
                await websocket.close()
                return

            result = await db.execute(
                select(Camera)
                .where(Camera.session_id == session_id)
                .order_by(Camera.camera_name)
                .limit(1)
            )
            camera = result.scalar_one_or_none()
            if camera is None:
                await websocket.send_json({"error": "No cameras configured for this session"})
                await websocket.close()
                return

        # Use provided camera_index or auto-scan
        if camera_index >= 0:
            logger.info("Using requested camera index %d", camera_index)
        else:
            camera_index = 0
            for idx in range(6):
                test_cap = cv2.VideoCapture(idx)
                if test_cap.isOpened():
                    camera_index = idx
                    test_cap.release()
                    break
                test_cap.release()
            logger.info("Auto-scanned: using camera index %d", camera_index)

        # ── 2. Initialise MediaPipe PoseLandmarker ──────────────────
        landmarker = _init_mediapipe()

        # ── 3. Open camera ─────────────────────────────────────────
        cap = cv2.VideoCapture(camera_index)
        use_synthetic = False
        if not cap.isOpened():
            logger.warning("Camera %d unavailable, using synthetic stream", camera_index)
            use_synthetic = True

        if not use_synthetic:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.camera_min_resolution_width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.camera_min_resolution_height)
            try:
                ret, test_frame = await asyncio.wait_for(
                    asyncio.to_thread(cap.read), timeout=2.0
                )
                if not ret:
                    use_synthetic = True
                    cap.release()
                    logger.warning("Camera read test failed, using synthetic")
            except asyncio.TimeoutError:
                use_synthetic = True
                cap.release()
                logger.warning("Camera read test timed out, using synthetic")

        # ── 4. Streaming loop ──────────────────────────────────────
        frame_count = 0
        fps_start = time.time()
        fps_current = 0.0
        synth_angle = 0.0
        read_failures = 0

        while True:
            if use_synthetic:
                await asyncio.sleep(0.033)
                synth_angle += 0.05
                frame_b64, landmarks, metrics = _generate_synthetic_frame(synth_angle)
                frame_count += 1
            else:
                ret, frame = await asyncio.to_thread(cap.read)
                if not ret:
                    read_failures += 1
                    if read_failures >= 5:
                        logger.warning("Camera read failed %d times, switching to synthetic", read_failures)
                        use_synthetic = True
                        cap.release()
                        continue
                    await asyncio.sleep(0.1)
                    continue
                read_failures = 0
                frame_count += 1
                frame_b64, landmarks, metrics = await asyncio.to_thread(
                    _process_frame, frame, landmarker
                )

            # ── Persist per-frame landmarks while the session is RECORDING ──
            # (single-camera finalization reads these back via LandmarkFrame
            # rows once /record/stop is called)
            if landmarks:
                status_result = await recording_db.execute(
                    select(AssessmentSession.status).where(
                        AssessmentSession.session_id == session_id
                    )
                )
                current_status = status_result.scalar_one_or_none()
                if current_status == SessionStatus.RECORDING:
                    recording_db.add(LandmarkFrame(
                        session_id=session_id,
                        frame_number=recording_frame_counter,
                        timestamp=datetime.now(timezone.utc),
                        landmark_data_json={"landmarks": landmarks, "metrics": metrics},
                    ))
                    await recording_db.commit()
                    recording_frame_counter += 1

            elapsed = time.time() - fps_start
            if elapsed >= 1.0:
                fps_current = (frame_count + 1) / elapsed if not use_synthetic else 30.0
                frame_count = 0
                fps_start = time.time()

            try:
                await websocket.send_json({
                    "frame": frame_b64,
                    "landmarks": landmarks,
                    "metrics": metrics,
                    "fps": round(fps_current, 1),
                })
            except Exception:
                logger.info("WebSocket send failed – client disconnected")
                break

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected for session %s", session_id)
    except Exception:
        import traceback, sys
        tb = traceback.format_exc()
        logger.exception("WebSocket error for session %s", session_id)
        print(f"WS ERROR [{session_id}]: {tb}", file=sys.stderr, flush=True)
        try:
            await websocket.send_json({"error": f"Stream error: {str(sys.exc_info()[1])[:200]}"})
        except Exception:
            pass
    finally:
        if cap is not None:
            cap.release()
        await recording_db.close()
        # NOTE: landmarker is a shared global cached by _init_mediapipe() and
        # reused across connections — do not close it here, or every
        # subsequent connection gets a closed instance that silently returns
        # zero landmarks.
        logger.info("WebSocket resources released for session %s", session_id)
