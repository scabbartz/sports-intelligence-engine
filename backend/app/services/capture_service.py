"""
CaptureService — multi-camera recording via OpenCV with threading.
"""
import os
import time
import uuid
import logging
import threading
from datetime import datetime, timezone

import cv2

from app.core.config import settings
from app.db.session import async_session_factory
from app.models import Camera, VideoRecording, AssessmentSession, SessionStatus

logger = logging.getLogger(__name__)


class _CameraRecorder:
    """Thread worker that captures frames from a single camera."""

    def __init__(
        self,
        camera_index: int,
        output_path: str,
        fps: float,
        resolution: tuple[int, int],
        duration_seconds: float,
    ):
        self.camera_index = camera_index
        self.output_path = output_path
        self.fps = fps
        self.resolution = resolution
        self.duration_seconds = duration_seconds

        self.timestamps: list[float] = []
        self.frame_count = 0
        self.error: str | None = None
        self._stop_event = threading.Event()

    def run(self) -> None:
        """Open the camera, write frames for the requested duration."""
        cap = cv2.VideoCapture(self.camera_index)
        if not cap.isOpened():
            self.error = f"Failed to open camera {self.camera_index}"
            logger.error(self.error)
            return

        try:
            # Apply requested resolution
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.resolution[0])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.resolution[1])

            codec = cv2.VideoWriter_fourcc(*"mp4v")
            os.makedirs(os.path.dirname(self.output_path), exist_ok=True)
            writer = cv2.VideoWriter(
                self.output_path,
                codec,
                self.fps,
                self.resolution,
            )
            if not writer.isOpened():
                self.error = f"Failed to open VideoWriter for {self.output_path}"
                logger.error(self.error)
                return

            start_time = time.time()
            while not self._stop_event.is_set():
                elapsed = time.time() - start_time
                if elapsed >= self.duration_seconds:
                    break

                ret, frame = cap.read()
                if not ret:
                    logger.warning("Camera %d: failed to read frame", self.camera_index)
                    time.sleep(1.0 / self.fps)
                    continue

                self.timestamps.append(time.time())
                writer.write(frame)
                self.frame_count += 1

            writer.release()
            logger.info(
                "Camera %d recorded %d frames to %s",
                self.camera_index,
                self.frame_count,
                self.output_path,
            )
        finally:
            cap.release()

    def stop(self) -> None:
        """Signal the recording loop to stop."""
        self._stop_event.set()


class CaptureService:
    """Orchestrate multi-camera recording sessions.

    Each camera's video is stored under
    ``{storage_path}/{session_id}/camera_{position}_{timestamp}.mp4``.
    """

    async def record_session(
        self,
        session_id: uuid.UUID,
        camera_configs: list[dict],
        duration_seconds: float = 10.0,
    ) -> None:
        """Record from multiple cameras simultaneously.

        Args:
            session_id: AssessmentSession UUID.
            camera_configs: List of dicts with keys ``camera_index``,
                ``position``, ``resolution`` (e.g. ``"1280x720"``),
                ``fps``.
            duration_seconds: How long to record (default 10 s).
        """
        # Update session status
        async with async_session_factory() as db:
            session = await db.get(AssessmentSession, session_id)
            if session is None:
                raise ValueError(f"Session {session_id} not found")
            session.status = SessionStatus.RECORDING
            await db.commit()

        timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        session_dir = os.path.join(settings.storage_path, str(session_id))
        os.makedirs(session_dir, exist_ok=True)

        recorders: list[_CameraRecorder] = []
        threads: list[threading.Thread] = []

        for cfg in camera_configs:
            w_str, h_str = cfg["resolution"].split("x")
            resolution = (int(w_str), int(h_str))

            position = cfg.get("position", f"cam{cfg['camera_index']}")
            output_path = os.path.join(
                session_dir,
                f"camera_{position}_{timestamp_str}.mp4",
            )

            recorder = _CameraRecorder(
                camera_index=cfg["camera_index"],
                output_path=output_path,
                fps=cfg.get("fps", 30.0),
                resolution=resolution,
                duration_seconds=duration_seconds,
            )
            recorders.append(recorder)
            thread = threading.Thread(target=recorder.run, daemon=True)
            threads.append(thread)
            thread.start()

        # Wait for all threads to finish
        for thread in threads:
            thread.join()

        # Collect errors
        errors = [r.error for r in recorders if r.error is not None]

        # Persist VideoRecording rows
        async with async_session_factory() as db:
            session = await db.get(AssessmentSession, session_id)
            if session is None:
                raise ValueError(f"Session {session_id} disappeared during recording")

            for recorder, cfg in zip(recorders, camera_configs):
                if recorder.error:
                    continue

                # Find or create Camera row
                camera = Camera(
                    session_id=session_id,
                    camera_name=f"Camera {cfg['camera_index']}",
                    position=cfg.get("position", str(cfg["camera_index"])),
                    resolution=cfg.get("resolution", "1280x720"),
                    fps=cfg.get("fps", 30),
                )
                db.add(camera)
                await db.flush()

                recording = VideoRecording(
                    session_id=session_id,
                    camera_id=camera.camera_id,
                    file_path=recorder.output_path,
                    duration=recorder.frame_count / recorder.fps if recorder.fps else 0.0,
                    timestamp=datetime.now(timezone.utc),
                    status="RECORDED",
                )
                db.add(recording)

            if errors:
                session.status = SessionStatus.FAILED
                session.processing_status = f"Recording errors: {'; '.join(errors)}"
            else:
                session.status = SessionStatus.PROCESSING

            await db.commit()

        if errors:
            logger.error("Recording had errors: %s", errors)
        else:
            logger.info("Session %s recording complete, ready for processing", session_id)
