"""
Local multi-camera capture service.

Opens cv2.VideoCapture devices by integer index (USB / built-in webcam) or
HTTP/RTSP URL (IP Webcam app on Android — http://<phone_ip>:8080/video) and
runs the same per-frame pipeline as the remote WebSocket capture endpoint:
pose detection, ChArUco calibration, recording — broadcasting results to
session_hub so the operator dashboard gets live frames and status updates.

Each camera runs in its own asyncio Task (which offloads blocking cv2 calls
to the thread-pool via asyncio.to_thread).  Tasks are stored per-session and
cancelled / awaited cleanly by stop_local_capture before finalization runs.
"""
import asyncio
import logging
import os
import threading
from datetime import datetime, timezone
from queue import Empty, Queue
from uuid import UUID

import cv2
import numpy as np
import requests

from app.core.config import settings
from app.db.session import async_session_factory
from app.models.camera import Camera, CameraConnectionStatus, LandmarkFrame, VideoRecording
from app.services import charuco_calibration, session_hub
from app.services.pose_processing import _init_mediapipe, _process_frame

logger = logging.getLogger(__name__)

_DB_SYNC_INTERVAL = 10

# MSMF on Windows serialises hardware-bus access: two VideoCapture() calls
# that open the same integrated-webcam bus simultaneously both block until
# the first one finishes, then the second one times out.  This lock ensures
# only one MSMF open happens at a time across all capture-loop threads.
_msmf_open_lock = threading.Lock()

_stop_events: dict[UUID, asyncio.Event] = {}
_capture_tasks: dict[UUID, list[asyncio.Task]] = {}


def start_local_capture(
    session_id: UUID,
    camera_specs: list[dict],
) -> None:
    """
    Launch one asyncio capture task per camera spec.

    Each spec: {"camera_id": UUID, "source": int | str, "position": str}.
    source is either a cv2 integer index (USB) or an HTTP/RTSP URL string
    (e.g. "http://192.168.43.2:8080/video" for IP Webcam on Android).
    Must be called from within the running event loop (i.e. inside a FastAPI
    request handler or background task).
    """
    stop_event = asyncio.Event()
    _stop_events[session_id] = stop_event

    tasks = [
        asyncio.create_task(
            _capture_loop(
                session_id,
                spec["camera_id"],
                spec["source"],
                spec["position"],
                stop_event,
            ),
            name=f"local-capture-{session_id}-{spec['position']}",
        )
        for spec in camera_specs
    ]
    _capture_tasks[session_id] = tasks
    logger.info(
        "Started %d local capture task(s) for session %s",
        len(tasks), session_id,
    )


async def stop_local_capture(session_id: UUID) -> None:
    """
    Signal every capture loop for this session to stop and wait for them to
    finish (so VideoRecording rows are committed before the caller proceeds
    to finalization).
    """
    event = _stop_events.pop(session_id, None)
    if event:
        event.set()

    tasks = _capture_tasks.pop(session_id, [])
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)

    logger.info("Local capture stopped for session %s", session_id)


def is_active(session_id: UUID) -> bool:
    return session_id in _capture_tasks


async def _capture_loop(
    session_id: UUID,
    camera_id: UUID,
    source: int | str,
    position: str,
    stop_event: asyncio.Event,
) -> None:
    # int sources may try MSMF (≤5s) then DSHOW (≤6s); allow headroom.
    timeout = 12.0 if isinstance(source, str) else 14.0
    try:
        cap = await asyncio.wait_for(asyncio.to_thread(_open_capture, source), timeout=timeout)
    except asyncio.TimeoutError:
        cap = None
        logger.error("Timed out opening camera source %r after %.0fs", source, timeout)

    if cap is None:
        logger.error(
            "Could not open camera source %r for session %s — "
            "check that the camera is connected (USB) or IP Webcam is running (phone).",
            source, session_id,
        )
        async with async_session_factory() as _db:
            _cam = await _db.get(Camera, camera_id)
            if _cam:
                _cam.connection_status = CameraConnectionStatus.PENDING.value
                await _db.commit()
        await session_hub.broadcast(session_id, {
            "type": "status",
            "camera_id": str(camera_id),
            "position": position,
            "value": CameraConnectionStatus.PENDING.value,
        })
        return

    db = async_session_factory()
    video_writer: cv2.VideoWriter | None = None
    video_path: str | None = None
    record_start_time: datetime | None = None
    recording_frame_counter = 0
    frame_counter = 0

    try:
        camera = await db.get(Camera, camera_id)
        now = datetime.now(timezone.utc)
        camera.last_seen_at = now
        await db.commit()
        await db.refresh(camera)

        landmarker = _init_mediapipe()

        # MSMF on Windows needs several read attempts before the pipeline
        # delivers its first frame (especially when multiple cameras open
        # simultaneously and share a hardware bus).  Allow up to 5 seconds
        # of warmup retries before treating a read failure as fatal.
        _warmup_deadline = asyncio.get_event_loop().time() + 5.0
        _warmup_done = False

        # DSHOW webcams routinely stall for ~1s and return empty reads, then
        # recover.  A single empty read must NOT kill the feed — tolerate a run
        # of consecutive failures (~4s at 30fps) before giving up.
        _MAX_CONSECUTIVE_FAILS = 120
        _consecutive_fails = 0

        while not stop_event.is_set():
            ret, frame = await asyncio.to_thread(cap.read)
            if not ret or frame is None:
                if not _warmup_done and asyncio.get_event_loop().time() < _warmup_deadline:
                    await asyncio.sleep(0.1)
                    continue
                _consecutive_fails += 1
                if _consecutive_fails >= _MAX_CONSECUTIVE_FAILS:
                    logger.warning(
                        "Camera source %r stopped yielding frames after %d consecutive failures",
                        source, _consecutive_fails,
                    )
                    break
                await asyncio.sleep(0.03)   # brief pause, then retry — DSHOW recovers
                continue
            _consecutive_fails = 0
            _warmup_done = True

            frame_b64, landmarks, metrics = await asyncio.to_thread(
                _process_frame, frame, landmarker
            )
            frame_counter += 1

            if frame_counter % _DB_SYNC_INTERVAL == 0:
                await db.refresh(camera)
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
                if charuco_calibration.is_sufficient(camera_id):
                    try:
                        intrinsics = charuco_calibration.calibrate(camera_id)
                    except Exception:
                        logger.exception(
                            "Intrinsic calibration failed for camera %s", camera_id
                        )
                    else:
                        camera.intrinsics_json = intrinsics
                        camera.connection_status = CameraConnectionStatus.CALIBRATED.value
                        await db.commit()
                        await db.refresh(camera)
                        charuco_calibration.pop_collector(camera_id)
                        await session_hub.broadcast(session_id, {
                            "type": "status",
                            "camera_id": str(camera_id),
                            "position": position,
                            "value": camera.connection_status,
                        })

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
                    video_writer = cv2.VideoWriter(
                        video_path, fourcc,
                        camera.fps or settings.camera_min_fps,
                        (w, h),
                    )
                    record_start_time = datetime.now(timezone.utc)
                    logger.info(
                        "Camera %s (source %r) recording to %s",
                        camera_id, source, video_path,
                    )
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
                await _finalize_writer(db, session_id, camera_id, video_writer, video_path, record_start_time)
                video_writer = None
                video_path = None
                record_start_time = None

    finally:
        if video_writer is not None:
            await _finalize_writer(db, session_id, camera_id, video_writer, video_path, record_start_time)
        await asyncio.to_thread(cap.release)
        await db.close()
        logger.info("Local capture loop ended: camera %s source %r", camera_id, source)


async def _finalize_writer(
    db,
    session_id: UUID,
    camera_id: UUID,
    writer: cv2.VideoWriter,
    path: str | None,
    started_at: datetime | None,
) -> None:
    await asyncio.to_thread(writer.release)
    if path is None:
        return
    duration = (
        (datetime.now(timezone.utc) - started_at).total_seconds()
        if started_at else 0.0
    )
    db.add(VideoRecording(
        session_id=session_id,
        camera_id=camera_id,
        file_path=path,
        duration=duration,
        timestamp=started_at or datetime.now(timezone.utc),
        status="RECORDED",
    ))
    await db.commit()


class MJPEGCapture:
    """Drop-in cv2.VideoCapture replacement for HTTP MJPEG streams.

    OpenCV's FFMPEG backend fails to negotiate MJPEG-over-HTTP from IP Webcam.
    This class reads the multipart stream directly with `requests`, extracts
    JPEG frames by scanning for SOI/EOI markers, and exposes the same
    `isOpened() / read() / release()` interface so the rest of the capture
    loop is unchanged.
    """

    _CONNECT_TIMEOUT = 8.0   # seconds to wait for first frame
    _READ_TIMEOUT    = 5.0   # seconds to wait per frame in read()

    def __init__(self, url: str) -> None:
        self._url = url
        self._queue: Queue = Queue(maxsize=2)
        self._running = True
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()
        # Wait up to _CONNECT_TIMEOUT for the first frame to confirm the
        # stream is actually alive before reporting isOpened().
        try:
            first = self._queue.get(timeout=self._CONNECT_TIMEOUT)
            self._queue.put(first)   # put it back so read() sees it
            self._opened = True
        except Empty:
            self._opened = False
            self._running = False

    def _reader(self) -> None:
        try:
            with requests.get(self._url, stream=True, timeout=10) as resp:
                resp.raise_for_status()
                buf = b""
                for chunk in resp.iter_content(chunk_size=4096):
                    if not self._running:
                        break
                    buf += chunk
                    # Extract all complete JPEG frames from the buffer.
                    while True:
                        start = buf.find(b"\xff\xd8")
                        end   = buf.find(b"\xff\xd9", start + 2 if start != -1 else 0)
                        if start == -1 or end == -1:
                            break
                        jpg  = buf[start : end + 2]
                        buf  = buf[end + 2:]
                        frame = cv2.imdecode(
                            np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR
                        )
                        if frame is not None:
                            if self._queue.full():
                                try:
                                    self._queue.get_nowait()
                                except Empty:
                                    pass
                            self._queue.put(frame)
        except Exception as exc:
            logger.warning("MJPEGCapture reader error (%s): %s", self._url, exc)
        finally:
            self._running = False

    def isOpened(self) -> bool:
        return self._opened

    def read(self) -> tuple[bool, cv2.typing.MatLike | None]:
        try:
            return True, self._queue.get(timeout=self._READ_TIMEOUT)
        except Empty:
            return False, None

    def release(self) -> None:
        self._running = False
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)


def _can_deliver_frame(cap: "cv2.VideoCapture", attempts: int = 20, per_read: float = 0.1) -> bool:
    """Return True only if the capture actually yields a real frame.

    `isOpened()` is NOT sufficient on Windows: phantom / virtual devices
    (and a webcam whose MSMF source-reader fails to start) report opened but
    every grab returns error -1072873822 / a None frame.  MSMF also needs a
    few warm-up grabs before the first real frame, so we retry briefly.
    """
    for _ in range(attempts):
        try:
            ret, frame = cap.read()
        except Exception:
            return False
        if ret and frame is not None and getattr(frame, "size", 0) > 0:
            return True
        time.sleep(per_read)
    return False


def _try_backend(source: int, backend_flag: int | None, deadline: float) -> "cv2.VideoCapture | None":
    """Open `source` on one backend and validate frame delivery, but give up
    after `deadline` seconds.

    A phantom MSMF device can take ~9s just to *open* (then never grabs), which
    would blow the whole open budget before the DSHOW fallback runs.  We do the
    blocking open+validate in a daemon thread and abandon it if it overruns —
    the thread releases its own handle when it eventually finishes, so we don't
    leak the device.
    """
    box: dict[str, "cv2.VideoCapture | None"] = {"cap": None}

    def _work() -> None:
        cap = (
            cv2.VideoCapture(source, backend_flag)
            if backend_flag is not None
            else cv2.VideoCapture(source)   # MSMF (Windows default)
        )
        if cap.isOpened() and _can_deliver_frame(cap, attempts=12, per_read=0.08):
            box["cap"] = cap
        else:
            cap.release()

    t = threading.Thread(target=_work, daemon=True)
    t.start()
    t.join(deadline)
    if t.is_alive():
        # Overran the deadline.  Hand ownership of any handle this thread
        # eventually produces to a cleanup so we don't leak the device.
        def _reap() -> None:
            t.join()
            if box["cap"] is not None:
                box["cap"].release()
                box["cap"] = None
        threading.Thread(target=_reap, daemon=True).start()
        return None
    return box["cap"]


def _open_capture(source: int | str) -> "cv2.VideoCapture | MJPEGCapture | None":
    if isinstance(source, int):
        # Serialise hardware-bus access: two parallel MSMF/DSHOW opens on the
        # same integrated-webcam bus deadlock each other.
        with _msmf_open_lock:
            # MSMF first (Windows default) — best for real integrated webcams.
            # Time-boxed so a phantom device's ~9s open can't eat the budget.
            cap = _try_backend(source, None, deadline=5.0)
            if cap is not None:
                logger.info("Opened camera index %d via MSMF", source)
                return cap

            # DSHOW fallback — maps cameras MSMF can't stream, plus virtual
            # cams (DroidCam / OBS).  This is the path that works for an index
            # whose MSMF entry is a non-grabbable phantom.
            cap = _try_backend(source, cv2.CAP_DSHOW, deadline=6.0)
            if cap is not None:
                logger.info("Opened camera index %d via DSHOW", source)
                return cap

        logger.error(
            "Camera index %d delivered no frames on MSMF or DSHOW "
            "(likely a phantom/virtual device — pick a different camera).",
            source,
        )
        return None
    else:
        # HTTP MJPEG stream (IP Webcam) — OpenCV's FFMPEG backend can't
        # negotiate multipart/x-mixed-replace, so use MJPEGCapture instead.
        cap = MJPEGCapture(source)
        return cap if cap.isOpened() else None
