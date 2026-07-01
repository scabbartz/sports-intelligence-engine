"""
CameraManager — detect, validate, and sync-check USB/CSI cameras via OpenCV.
"""
import base64
import threading
import time
import logging
from typing import Any

import cv2
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

# Serialise MSMF/DSHOW opens: parallel opens on the same integrated-webcam bus
# collide and make even a working camera fail.  Preview requests arrive
# concurrently (the setup page previews every camera at once), so they must
# take turns through this lock.
_open_lock = threading.Lock()


class CameraManager:
    """Detect attached cameras and validate their capabilities."""

    MAX_CAMERAS_TO_CHECK = 8

    def detect_cameras(self) -> list[dict[str, Any]]:
        """Enumerate available cameras via cv2.VideoCapture.

        Two-phase detection:
        1. Sequential MSMF probe — MSMF correctly enumerates real cameras
           (built-in, USB) at their natural indices.  Sequential avoids
           hardware-bus contention when multiple integrated webcam sensors
           are probed simultaneously (parallel MSMF opens time out).
        2. Parallel DSHOW probe for indices MSMF couldn't open — DSHOW is
           needed for virtual cameras (DroidCam, OBS Virtual Camera) that
           MSMF doesn't enumerate at the same integer index.  Parallel with
           a 4-second deadline prevents ghost DSHOW entries from stalling.
        """
        import threading

        msmf_found: set[int] = set()
        cameras: list[dict[str, Any]] = []

        def _meta(cap: "cv2.VideoCapture") -> dict[str, Any]:
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            backend = cap.getBackendName() if hasattr(cap, "getBackendName") else ""
            return {"width": width, "height": height, "fps": fps, "backend": backend}

        def _grab_validated_frame(cap: "cv2.VideoCapture", attempts: int = 15) -> "np.ndarray | None":
            """Return a real frame, or None if the camera can't deliver one.

            isOpened() is not enough on Windows: phantom / virtual devices
            (and a webcam whose MSMF source-reader can't start) report opened
            but every grab fails with error -1072873822.  MSMF needs a few
            warm-up grabs, so retry briefly before giving up.
            """
            for _ in range(attempts):
                try:
                    ret, frame = cap.read()
                except Exception:
                    return None
                if ret and frame is not None and getattr(frame, "size", 0) > 0:
                    return frame
                time.sleep(0.08)
            return None

        def _encode_thumb(frame: "np.ndarray") -> str | None:
            """Encode a frame as a small base64 JPEG thumbnail for the UI."""
            try:
                h_f, w_f = frame.shape[:2]
                scale = min(320 / w_f, 240 / h_f, 1.0)
                thumb = cv2.resize(
                    frame,
                    (max(1, int(w_f * scale)), max(1, int(h_f * scale))),
                    interpolation=cv2.INTER_AREA,
                )
                ok, buf = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, 65])
                if ok:
                    return base64.b64encode(buf.tobytes()).decode()
            except Exception:
                pass
            return None

        # ── Phase 1: sequential MSMF ─────────────────────────────────────
        # Each probe runs in a daemon thread so a camera held open by a
        # previous capture loop (MSMF is exclusive) doesn't block detect
        # forever.  Sequential: we start the next thread only after the
        # previous one finishes or its 3-second deadline expires.
        msmf_results: dict[int, dict[str, Any]] = {}

        def _msmf_probe(idx: int, ev: threading.Event) -> None:
            try:
                cap = cv2.VideoCapture(idx)   # default = MSMF on Windows
                frame = _grab_validated_frame(cap) if cap.isOpened() else None
                if frame is None:
                    cap.release()
                    return
                meta = _meta(cap)
                meta["preview"] = _encode_thumb(frame)
                cap.release()
                msmf_results[idx] = meta
            except Exception:
                pass
            finally:
                ev.set()

        for idx in range(self.MAX_CAMERAS_TO_CHECK):
            ev = threading.Event()
            t = threading.Thread(target=_msmf_probe, args=(idx, ev), daemon=True)
            t.start()
            ev.wait(timeout=5.0)          # sequential: next starts only after this one settles
                                          # (frame-grab validation needs more time than a bare open)
            if idx in msmf_results:
                msmf_found.add(idx)
                meta = msmf_results[idx]
                fps = meta["fps"] if meta["fps"] > 0 else 30.0
                cameras.append({
                    "index": idx,
                    "resolution": f"{meta['width']}x{meta['height']}",
                    "fps": round(fps, 1),
                    "name": "",          # numbered after sort
                    "backend": meta["backend"],
                    "is_live": True,
                    "preview": meta.get("preview"),
                })

        # ── Phase 2: parallel DSHOW for indices MSMF missed ──────────────
        dshow_results: dict[int, dict[str, Any]] = {}
        events: list[tuple[int, threading.Event]] = []

        def _dshow_probe(idx: int, ev: threading.Event) -> None:
            try:
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
                frame = _grab_validated_frame(cap) if cap.isOpened() else None
                if frame is None:
                    cap.release()
                    return
                meta = _meta(cap)
                meta["preview"] = _encode_thumb(frame)
                cap.release()
                dshow_results[idx] = meta
            except Exception:
                pass
            finally:
                ev.set()

        for idx in range(self.MAX_CAMERAS_TO_CHECK):
            if idx in msmf_found:
                continue
            ev = threading.Event()
            events.append((idx, ev))
            t = threading.Thread(target=_dshow_probe, args=(idx, ev), daemon=True)
            t.start()

        deadline = time.time() + 6.0
        for _, ev in events:
            remaining = max(0.0, deadline - time.time())
            ev.wait(timeout=remaining)

        for idx, _ in events:
            meta = dshow_results.get(idx)
            if meta is None:
                continue
            fps = meta["fps"] if meta["fps"] > 0 else 30.0
            cameras.append({
                "index": idx,
                "resolution": f"{meta['width']}x{meta['height']}",
                "fps": round(fps, 1),
                "name": "",
                "backend": meta["backend"],
                "is_live": True,
                "preview": meta.get("preview"),
            })

        cameras.sort(key=lambda c: c["index"])
        for i, cam in enumerate(cameras):
            cam["name"] = f"Webcam {i + 1}"

        logger.info("Detected %d camera(s) in parallel scan", len(cameras))
        return cameras

    def preview_camera(self, index: int, timeout_s: float = 10.0) -> str | None:
        """Capture one validated frame from camera `index` as a base64 JPEG.

        Mirrors local_camera_capture._open_capture: try MSMF first, fall back
        to DSHOW, and require an ACTUAL frame (not just isOpened()/grab()) so a
        phantom device reports "No signal".  Serialised behind `_open_lock`
        because the setup page previews every camera at once and parallel MSMF
        opens on the same bus would make a working camera fail.  Runs in a
        daemon thread so a slow/hung open can be abandoned after `timeout_s`.
        """
        result: list[bytes | None] = [None]
        done = threading.Event()

        def _grab_frame(cap: "cv2.VideoCapture", attempts: int = 12) -> "np.ndarray | None":
            for _ in range(attempts):
                ret, frame = cap.read()
                if ret and frame is not None and getattr(frame, "size", 0) > 0:
                    return frame
                time.sleep(0.08)
            return None

        def _read() -> None:
            frame = None
            with _open_lock:
                # MSMF (Windows default) — best for real integrated webcams.
                cap = cv2.VideoCapture(index)
                if cap.isOpened():
                    frame = _grab_frame(cap)
                cap.release()
                if frame is None:
                    # DSHOW fallback — catches cameras MSMF can't stream and
                    # virtual cams; this is what works for an index whose MSMF
                    # entry is a non-grabbable phantom.
                    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
                    if cap.isOpened():
                        frame = _grab_frame(cap)
                    cap.release()
            if frame is not None:
                h_f, w_f = frame.shape[:2]
                scale = min(320 / w_f, 240 / h_f, 1.0)
                thumb = cv2.resize(
                    frame,
                    (max(1, int(w_f * scale)), max(1, int(h_f * scale))),
                    interpolation=cv2.INTER_AREA,
                )
                ok, buf = cv2.imencode(".jpg", thumb, [cv2.IMWRITE_JPEG_QUALITY, 65])
                if ok:
                    result[0] = buf.tobytes()
            done.set()

        t = threading.Thread(target=_read, daemon=True)
        t.start()
        done.wait(timeout=timeout_s)
        if result[0] is None:
            return None
        return base64.b64encode(result[0]).decode()

    def validate_camera(
        self,
        camera_index: int,
        expected_resolution: tuple[int, int] | None = None,
        expected_fps: float | None = None,
    ) -> dict[str, Any]:
        """Open a camera and verify its capabilities meet minimum requirements.

        Args:
            camera_index: 0-based camera index.
            expected_resolution: (width, height) minimum.  Defaults to config.
            expected_fps: minimum frames per second.  Defaults to config.

        Returns:
            dict with keys: valid, resolution, fps, errors.
        """
        if expected_resolution is None:
            expected_resolution = (
                settings.camera_min_resolution_width,
                settings.camera_min_resolution_height,
            )
        if expected_fps is None:
            expected_fps = float(settings.camera_min_fps)

        errors: list[str] = []
        cap = cv2.VideoCapture(camera_index)
        if not cap.isOpened():
            return {
                "valid": False,
                "resolution": "N/A",
                "fps": 0.0,
                "errors": [f"Failed to open camera at index {camera_index}"],
            }

        try:
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            if fps <= 0:
                fps = 30.0  # fallback

            if width < expected_resolution[0] or height < expected_resolution[1]:
                errors.append(
                    f"Resolution {width}x{height} below minimum "
                    f"{expected_resolution[0]}x{expected_resolution[1]}"
                )
            if fps < expected_fps:
                errors.append(
                    f"FPS {fps:.1f} below minimum {expected_fps:.1f}"
                )

            valid = len(errors) == 0
            return {
                "valid": valid,
                "resolution": f"{width}x{height}",
                "fps": round(fps, 1),
                "errors": errors,
            }
        finally:
            cap.release()

    def validate_all_sync(self, camera_indices: list[int]) -> dict[str, Any]:
        """Check frame timestamps across multiple cameras for synchronization.

        Opens every camera, grabs one frame and records the wall-clock time.
        The maximum delta between the earliest and latest timestamp must be
        within ``settings.camera_sync_tolerance_ms``.

        Returns:
            dict with keys: synced, timestamps, max_delta_ms.
        """
        caps: list[cv2.VideoCapture] = []
        timestamps: list[float] = []

        try:
            for idx in camera_indices:
                cap = cv2.VideoCapture(idx)
                if not cap.isOpened():
                    # Try to release any already-opened caps before bailing
                    for c in caps:
                        c.release()
                    return {
                        "synced": False,
                        "timestamps": [],
                        "max_delta_ms": float("inf"),
                        "error": f"Failed to open camera at index {idx}",
                    }
                caps.append(cap)

            # Warm-up: grab a few frames to let auto-exposure settle
            for _ in range(5):
                for cap in caps:
                    cap.grab()

            # Now capture one frame from each and record wall-clock time
            for cap in caps:
                _ = cap.grab()
                timestamps.append(time.time())

            max_delta_ms = (max(timestamps) - min(timestamps)) * 1000
            synced = max_delta_ms <= settings.camera_sync_tolerance_ms

            logger.info(
                "Sync check: max_delta=%.2f ms, tolerance=%d ms, synced=%s",
                max_delta_ms,
                settings.camera_sync_tolerance_ms,
                synced,
            )

            return {
                "synced": synced,
                "timestamps": timestamps,
                "max_delta_ms": round(max_delta_ms, 2),
            }
        finally:
            for cap in caps:
                cap.release()
