"""
Cameras API - read camera configurations, run validation checks, and detect physical cameras.
"""
import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.db.session import get_db
from app.models.assessment_session import AssessmentSession
from app.models.camera import Camera
from app.schemas.session import CameraResponse
from app.services.camera_manager import CameraManager

router = APIRouter(prefix="/sessions/{session_id}/cameras", tags=["cameras"])

# Separate router for session-less camera endpoints
detect_router = APIRouter(prefix="/cameras", tags=["cameras"])


class CameraValidationResult(BaseModel):
    """Individual camera validation result."""
    camera_id: UUID
    camera_name: str
    valid: bool
    message: str | None = None


class CameraValidationResponse(BaseModel):
    """Structured validation results for all cameras in a session."""
    session_id: UUID
    all_valid: bool
    cameras: list[CameraValidationResult]


class CameraDetectItem(BaseModel):
    """A detected physical camera."""
    index: int
    resolution: str
    fps: float
    name: str
    backend: str = ""
    is_live: bool = False
    preview: str | None = None


class CameraDetectResponse(BaseModel):
    """Response from physical camera detection."""
    cameras: list[CameraDetectItem]
    count: int


_DEFAULT_RES_W = 1280
_DEFAULT_RES_H = 720
_DEFAULT_MIN_FPS = 30


@router.get("", response_model=list[CameraResponse])
async def list_cameras(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[Camera]:
    """List all cameras registered for a session."""
    # Verify session exists
    result = await db.execute(
        select(AssessmentSession).where(AssessmentSession.session_id == session_id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    result = await db.execute(
        select(Camera)
        .where(Camera.session_id == session_id)
        .order_by(Camera.camera_name)
    )
    return result.scalars().all()


@router.post("/validate", response_model=CameraValidationResponse)
async def validate_cameras(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> CameraValidationResponse:
    """Validate all cameras for a session.

    Checks:
    - Camera exists and has valid configuration
    - Resolution meets minimum (1280x720)
    - FPS meets minimum (30)
    - Position is a recognised value
    """
    # Verify session exists
    session_result = await db.execute(
        select(AssessmentSession).where(AssessmentSession.session_id == session_id)
    )
    if session_result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    result = await db.execute(
        select(Camera)
        .where(Camera.session_id == session_id)
        .order_by(Camera.camera_name)
    )
    cameras = result.scalars().all()

    if not cameras:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No cameras configured for this session",
        )

    valid_positions = {"Front", "Left", "Right", "Rear", "Overhead"}
    validated: list[CameraValidationResult] = []

    for cam in cameras:
        issues: list[str] = []

        # Check position
        if cam.position not in valid_positions:
            issues.append(f"Unknown position '{cam.position}'")

        # Check resolution
        try:
            w_str, h_str = cam.resolution.lower().split("x")
            w, h = int(w_str), int(h_str)
            if w < _DEFAULT_RES_W or h < _DEFAULT_RES_H:
                issues.append(f"Resolution {cam.resolution} below minimum {_DEFAULT_RES_W}x{_DEFAULT_RES_H}")
        except (ValueError, AttributeError):
            issues.append(f"Resolution '{cam.resolution}' is not in WIDTHxHEIGHT format")

        # Check FPS
        if cam.fps < _DEFAULT_MIN_FPS:
            issues.append(f"FPS {cam.fps} below minimum {_DEFAULT_MIN_FPS}")

        validated.append(
            CameraValidationResult(
                camera_id=cam.camera_id,
                camera_name=cam.camera_name,
                valid=len(issues) == 0,
                message="; ".join(issues) if issues else "OK",
            )
        )

    all_valid = all(v.valid for v in validated)
    return CameraValidationResponse(
        session_id=session_id,
        all_valid=all_valid,
        cameras=validated,
    )


# ---------------------------------------------------------------------------
# Physical camera detection endpoints
# ---------------------------------------------------------------------------


@router.get("/detect", response_model=CameraDetectResponse)
async def detect_cameras_for_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> CameraDetectResponse:
    """Detect physical cameras available on the system (session-scoped).

    Uses OpenCV to enumerate connected USB/CSI cameras. The session must
    exist but the detection is purely hardware-based — it does not depend
    on the session's registered cameras.
    """
    # Verify session exists
    result = await db.execute(
        select(AssessmentSession).where(AssessmentSession.session_id == session_id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    manager = CameraManager()
    detected = await asyncio.to_thread(manager.detect_cameras)

    return CameraDetectResponse(
        cameras=[CameraDetectItem(**cam) for cam in detected],
        count=len(detected),
    )


class StreamTestResponse(BaseModel):
    ok: bool
    message: str


@detect_router.get("/test-stream", response_model=StreamTestResponse)
async def test_stream_url(url: str) -> StreamTestResponse:
    """Try to fetch one JPEG frame from an IP Webcam MJPEG URL.

    Uses `requests` directly (not cv2.VideoCapture) because OpenCV's FFMPEG
    backend cannot negotiate multipart/x-mixed-replace MJPEG streams.
    Runs in a thread with a hard 8-second timeout.
    """
    import asyncio
    import cv2
    import numpy as np
    import requests as req

    def _try_fetch(u: str) -> tuple[bool, str]:
        try:
            with req.get(u, stream=True, timeout=6) as resp:
                resp.raise_for_status()
                buf = b""
                for chunk in resp.iter_content(chunk_size=4096):
                    buf += chunk
                    start = buf.find(b"\xff\xd8")
                    end   = buf.find(b"\xff\xd9", start + 2 if start != -1 else 0)
                    if start != -1 and end != -1:
                        jpg = buf[start : end + 2]
                        frame = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                        if frame is not None:
                            h, w = frame.shape[:2]
                            return True, f"Stream OK — received a {w}×{h} frame from {u}"
                        return False, f"Found JPEG data but imdecode failed at {u}"
                    if len(buf) > 512 * 1024:
                        return False, f"Received 512 KB with no valid JPEG frame from {u}"
                return False, f"Stream closed before a complete frame arrived from {u}"
        except req.exceptions.ConnectionError:
            return False, f"Connection refused — is IP Webcam running at {u}?"
        except req.exceptions.HTTPError as exc:
            return False, f"HTTP {exc.response.status_code} from {u}"
        except Exception as exc:
            return False, str(exc)

    try:
        ok, msg = await asyncio.wait_for(asyncio.to_thread(_try_fetch, url), timeout=8.0)
    except asyncio.TimeoutError:
        ok, msg = False, "Timed out after 8s — check IP Webcam is running and the phone is on the same network"

    return StreamTestResponse(ok=ok, message=msg)


@detect_router.get("/detect", response_model=CameraDetectResponse)
async def detect_cameras_no_session() -> CameraDetectResponse:
    """Detect physical cameras available on the system (no session needed).

    Fast scan — opens each device to read metadata but does NOT read a frame,
    so virtual/ghost cameras that block on cap.read() don't stall the scan.
    Use /cameras/preview?index=N to fetch a live thumbnail for a specific camera.
    """
    manager = CameraManager()
    detected = await asyncio.to_thread(manager.detect_cameras)

    return CameraDetectResponse(
        cameras=[CameraDetectItem(**cam) for cam in detected],
        count=len(detected),
    )


class CameraPreviewResponse(BaseModel):
    index: int
    preview: str | None  # base64 JPEG, None if camera blocked / failed


@detect_router.get("/preview", response_model=CameraPreviewResponse)
async def get_camera_preview(index: int) -> CameraPreviewResponse:
    """Capture one frame from camera `index` and return it as a base64 JPEG thumbnail.

    preview_camera() runs cap.read() in a daemon thread with an 8-second
    internal timeout.  asyncio.wait_for adds a hard 10-second ceiling so
    the HTTP response is never blocked beyond that.
    """
    manager = CameraManager()
    try:
        preview = await asyncio.wait_for(
            asyncio.to_thread(manager.preview_camera, index),
            timeout=10.0,
        )
    except asyncio.TimeoutError:
        preview = None
    return CameraPreviewResponse(index=index, preview=preview)
