"""
Remote camera capture WebSocket endpoint.

Each remote camera device (phone/laptop browser) connects here with the
per-camera connection token issued by
``POST /sessions/{session_id}/cameras/connections``. Incoming binary
messages are JPEG frames; this endpoint:

- runs MediaPipe pose detection + joint-angle metrics on each frame
  (via ``app.services.pose_processing``),
- broadcasts the annotated frame + metrics to the operator dashboard
  (``session_hub``, keyed by ``session_id``),
- relays status pushes (e.g. "start calibration", "start recording")
  back to this camera's own socket (``session_hub``, keyed by ``camera_id``),
- while ``connection_status == CALIBRATING``, feeds frames to a per-camera
  ``CharucoCollector`` (``app.services.charuco_calibration``), broadcasts
  coverage progress, and on sufficient coverage runs intrinsic calibration,
  persists ``intrinsics_json``, and advances to ``CALIBRATED``,
- while ``connection_status == CALIBRATING_EXTRINSIC``, buffers raw ChArUco
  detections for Phase 5's extrinsic solver,
- while ``connection_status == RECORDING``, writes frames to a per-camera
  ``VideoWriter`` and persists ``LandmarkFrame`` rows tagged with this
  camera's ``camera_id``.
"""
import asyncio
import logging
import os
from datetime import datetime, timezone
from uuid import UUID

import cv2
import numpy as np
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.config import settings
from app.db.session import async_session_factory
from app.models.camera import Camera, CameraConnectionStatus, LandmarkFrame, VideoRecording
from app.services import charuco_calibration, session_hub
from app.services.camera_tokens import TokenValidationError, validate_connection_token
from app.services.pose_processing import _init_mediapipe, _process_frame

logger = logging.getLogger(__name__)

router = APIRouter()

# How often (in frames) to re-sync this camera's row from the DB and
# refresh `last_seen_at` — avoids a DB round-trip on every single frame.
_DB_SYNC_INTERVAL = 10


@router.websocket("/ws/capture/{camera_id}")
async def websocket_capture(
    websocket: WebSocket,
    camera_id: UUID,
    token: str = Query(...),
):
    db = async_session_factory()
    try:
        try:
            camera = await validate_connection_token(db, camera_id, token)
        except TokenValidationError as exc:
            logger.info("Capture WS rejected for camera %s: %s", camera_id, exc)
            await websocket.close(code=1008)
            return

        await websocket.accept()
        session_id = camera.session_id
        position = camera.position
        fps = camera.fps or settings.camera_min_fps

        now = datetime.now(timezone.utc)
        if camera.connection_status == CameraConnectionStatus.PENDING.value:
            camera.connection_status = CameraConnectionStatus.CONNECTED.value
        camera.connected_at = now
        camera.last_seen_at = now
        await db.commit()
        await db.refresh(camera)

        logger.info(
            "Capture WS connected: camera=%s session=%s position=%s status=%s",
            camera_id, session_id, position, camera.connection_status,
        )

        await session_hub.broadcast(session_id, {
            "type": "status",
            "camera_id": str(camera_id),
            "position": position,
            "value": camera.connection_status,
        })

        session_hub.subscribe(camera_id, websocket)

        landmarker = _init_mediapipe()
        video_writer = None
        video_path = None
        record_start_time = None
        frame_counter = 0
        recording_frame_counter = 0

        async def _finalize_recording() -> None:
            """Close the active VideoWriter (if any) and persist its row."""
            nonlocal video_writer, video_path, record_start_time
            if video_writer is None:
                return
            video_writer.release()
            duration = (datetime.now(timezone.utc) - record_start_time).total_seconds()
            db.add(VideoRecording(
                session_id=session_id,
                camera_id=camera_id,
                file_path=video_path,
                duration=duration,
                timestamp=record_start_time,
                status="RECORDED",
            ))
            await db.commit()
            video_writer = None

        try:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    break

                data = message.get("bytes")
                if data is None:
                    continue

                frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    continue

                frame_b64, landmarks, metrics = await asyncio.to_thread(
                    _process_frame, frame, landmarker
                )
                frame_counter += 1

                # Re-sync connection_status from the DB every frame, since
                # operator actions via REST endpoints (e.g. starting
                # calibration/recording) update it out-of-band and must take
                # effect on the very next frame. Only bump last_seen_at
                # periodically to limit write load.
                await db.refresh(camera)
                if frame_counter % _DB_SYNC_INTERVAL == 0:
                    camera.last_seen_at = datetime.now(timezone.utc)
                    await db.commit()

                status_value = camera.connection_status

                await session_hub.broadcast(session_id, {
                    "type": "frame",
                    "camera_id": str(camera_id),
                    "position": position,
                    "frame": frame_b64,
                    "metrics": metrics,
                })

                if status_value == CameraConnectionStatus.CALIBRATING.value:
                    coverage = charuco_calibration.add_intrinsic_frame(camera_id, frame)
                    progress_msg = {
                        "type": "calibration_progress",
                        "camera_id": str(camera_id),
                        "position": position,
                        **coverage,
                    }
                    await session_hub.broadcast(session_id, progress_msg)
                    await session_hub.broadcast(camera_id, progress_msg)
                    if charuco_calibration.is_sufficient(camera_id):
                        try:
                            intrinsics = charuco_calibration.calibrate(camera_id)
                        except Exception:
                            logger.exception("Intrinsic calibration failed for camera %s", camera_id)
                        else:
                            camera.intrinsics_json = intrinsics
                            camera.connection_status = CameraConnectionStatus.CALIBRATED.value
                            await db.commit()
                            await db.refresh(camera)
                            status_value = camera.connection_status
                            charuco_calibration.pop_collector(camera_id)
                            await session_hub.broadcast(session_id, {
                                "type": "status",
                                "camera_id": str(camera_id),
                                "position": position,
                                "value": status_value,
                            })
                            await session_hub.broadcast(camera_id, {"type": "status", "value": status_value})

                elif status_value == CameraConnectionStatus.CALIBRATING_EXTRINSIC.value:
                    ext_count, ext_detected = charuco_calibration.add_extrinsic_frame(camera_id, frame)
                    await session_hub.broadcast(session_id, {
                        "type": "extrinsic_progress",
                        "camera_id": str(camera_id),
                        "position": position,
                        "count": ext_count,
                        "board_detected": ext_detected,
                    })

                if status_value == CameraConnectionStatus.RECORDING.value:
                    if video_writer is None:
                        h, w = frame.shape[:2]
                        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                        session_dir = os.path.join(settings.storage_path, str(session_id))
                        os.makedirs(session_dir, exist_ok=True)
                        video_path = os.path.join(
                            session_dir, f"camera_{position}_{timestamp_str}.mp4"
                        )
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        video_writer = cv2.VideoWriter(video_path, fourcc, fps, (w, h))
                        record_start_time = datetime.now(timezone.utc)
                        logger.info("Camera %s recording to %s", camera_id, video_path)

                    video_writer.write(frame)

                    if landmarks:
                        db.add(LandmarkFrame(
                            session_id=session_id,
                            camera_id=camera_id,
                            frame_number=recording_frame_counter,
                            timestamp=datetime.now(timezone.utc),
                            landmark_data_json={"landmarks": landmarks, "metrics": metrics},
                        ))
                        await db.commit()
                        recording_frame_counter += 1
                elif video_writer is not None:
                    # Recording just ended (status moved to DONE/EXPIRED/etc.)
                    await _finalize_recording()
        except WebSocketDisconnect:
            logger.info("Capture WS disconnected for camera %s", camera_id)
        finally:
            await _finalize_recording()
            session_hub.unsubscribe(camera_id, websocket)
    finally:
        await db.close()


@router.websocket("/ws/session/{session_id}/monitor")
async def websocket_monitor(websocket: WebSocket, session_id: UUID):
    """Operator dashboard subscription: relays every broadcast for this session."""
    await websocket.accept()
    session_hub.subscribe(session_id, websocket)
    try:
        while True:
            # Dashboard sockets are receive-only; wait for disconnect.
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
    except WebSocketDisconnect:
        pass
    finally:
        session_hub.unsubscribe(session_id, websocket)
