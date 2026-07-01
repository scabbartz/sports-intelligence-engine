"""
Session control CTA endpoints — calibrate, start recording, stop recording.

Each endpoint validates the session exists, gathers camera configs from the
DB, and either triggers a synchronous call (calibrate) or kicks off
background work (record).  A stop endpoint cancels any in-flight recording
task.
"""
import asyncio
import io
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

import cv2
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.pipeline import _default_resolution
from app.core.config import settings
from app.core.security import generate_token
from app.db.session import get_db, async_session_factory
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.camera import Camera, CameraConnectionStatus, LandmarkFrame
from app.services import charuco_calibration, local_camera_capture, session_hub
from app.services.calibration_service import CalibrationService
from app.services.camera_tokens import invalidate_session_tokens
from app.services.multi_camera_finalizer import finalize_multi_camera_session
from app.services.single_camera_finalizer import finalize_single_camera_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sessions", tags=["session-controls"])

# ── Background task tracking ──────────────────────────────────────────

_active_tasks: dict[UUID, asyncio.Task] = {}


# ── Camera connection schemas ───────────────────────────────────────────

class CameraConnectionRequest(BaseModel):
    positions: list[str] = Field(
        ..., min_length=1,
        description="Position label per remote camera, e.g. ['Front', 'Left', 'Right']",
    )


class CameraConnectionResponse(BaseModel):
    camera_id: UUID
    position: str
    join_url: str
    expires_at: datetime


class LocalCameraSpec(BaseModel):
    index: int | None = Field(None, ge=0, description="cv2 integer index for USB / built-in webcam")
    url: str | None = Field(None, description="IP Webcam MJPEG URL, e.g. http://192.168.43.2:8080/video")
    position: str = Field(..., min_length=1)


class LocalCameraRequest(BaseModel):
    cameras: list[LocalCameraSpec] = Field(..., min_length=1)


class LocalCameraResponse(BaseModel):
    camera_id: UUID
    position: str
    source: str  # str representation: "0", "1", or the full URL


def _camera_configs_from_rows(cameras: list[Camera]) -> list[dict]:
    """Build the camera_configs dicts expected by CalibrationService / CaptureService."""
    return [
        {
            "camera_index": i,
            "position": cam.position,
            "resolution": cam.resolution,
            "fps": cam.fps,
        }
        for i, cam in enumerate(cameras)
    ]


async def _lookup_session_and_cameras(
    db: AsyncSession, session_id: UUID
) -> tuple[AssessmentSession, list[Camera]]:
    """Fetch session + cameras, raising 404 or 400 when absent."""
    session = await db.get(AssessmentSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    result = await db.execute(
        select(Camera).where(Camera.session_id == session_id)
    )
    cameras = result.scalars().all()
    if not cameras:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No cameras configured for this session",
        )
    return session, cameras


@router.post(
    "/{session_id}/cameras/connections",
    response_model=list[CameraConnectionResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_camera_connections(
    session_id: UUID,
    payload: CameraConnectionRequest,
    db: AsyncSession = Depends(get_db),
) -> list[CameraConnectionResponse]:
    """Create one remote-camera connection link per requested position.

    Each link embeds a single-use, time-limited token in its query string.
    The raw token is returned here ONLY — the database stores just its
    SHA-256 hash, so this response must be delivered to the camera device
    immediately (QR code / CTA link) and cannot be recovered later.
    """
    session = await db.get(AssessmentSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.camera_link_ttl_hours)
    responses: list[CameraConnectionResponse] = []

    for i, position in enumerate(payload.positions):
        raw_token, token_hash = generate_token()
        camera = Camera(
            session_id=session_id,
            camera_name=f"Camera-{i + 1}",
            position=position,
            resolution=_default_resolution(),
            fps=settings.camera_min_fps,
            token_hash=token_hash,
            connection_status=CameraConnectionStatus.PENDING.value,
            expires_at=expires_at,
        )
        db.add(camera)
        await db.flush()

        join_url = (
            f"{settings.frontend_base_url}/capture/{session_id}/{camera.camera_id}"
            f"?token={raw_token}"
        )
        responses.append(CameraConnectionResponse(
            camera_id=camera.camera_id,
            position=position,
            join_url=join_url,
            expires_at=expires_at,
        ))

    await db.commit()
    return responses


@router.post(
    "/{session_id}/cameras/local",
    response_model=list[LocalCameraResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_local_cameras(
    session_id: UUID,
    payload: LocalCameraRequest,
    db: AsyncSession = Depends(get_db),
) -> list[LocalCameraResponse]:
    """Register USB/DroidCam cameras by cv2 index and start local capture.

    Camera rows are created immediately in CONNECTED state (so the operator
    dashboard sees them as soon as it loads) and a background asyncio task
    per camera begins reading frames, running pose detection, and handling
    calibration / recording driven by the same REST endpoints used for remote
    cameras.
    """
    session = await db.get(AssessmentSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    now = datetime.now(timezone.utc)
    specs: list[dict] = []
    responses: list[LocalCameraResponse] = []

    for i, cam in enumerate(payload.cameras):
        if cam.index is None and not cam.url:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Camera at position '{cam.position}' must have either 'index' or 'url'",
            )
        source: int | str = cam.index if cam.index is not None else cam.url  # type: ignore[assignment]

        camera = Camera(
            session_id=session_id,
            camera_name=f"Local-{cam.position}",
            position=cam.position,
            resolution=_default_resolution(),
            fps=settings.camera_min_fps,
            connection_status=CameraConnectionStatus.CONNECTED.value,
            connected_at=now,
            last_seen_at=now,
        )
        db.add(camera)
        await db.flush()

        specs.append({
            "camera_id": camera.camera_id,
            "source": source,
            "position": cam.position,
        })
        responses.append(LocalCameraResponse(
            camera_id=camera.camera_id,
            position=cam.position,
            source=str(source),
        ))

    await db.commit()

    local_camera_capture.start_local_capture(session_id, specs)

    return responses


@router.get("/{session_id}/calibration/board")
async def get_calibration_board(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Return a printable PDF of the shared ChArUco calibration board.

    The board is rendered at exact physical size (25mm squares) on an A4
    page — print at 100% scale ("actual size" / no "fit to page") so the
    printed square dimensions match ``CHARUCO_SQUARE_LENGTH_M`` and the
    per-camera intrinsic calibration in ``charuco_calibration.py`` stays
    accurate.
    """
    session = await db.get(AssessmentSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    board = charuco_calibration.get_charuco_board()
    px_per_square = 160
    img = board.generateImage(
        (px_per_square * charuco_calibration.CHARUCO_SQUARES_X,
         px_per_square * charuco_calibration.CHARUCO_SQUARES_Y),
        marginSize=0,
    )
    ok, png_bytes = cv2.imencode(".png", img)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to render calibration board image",
        )

    board_w_mm = charuco_calibration.CHARUCO_SQUARES_X * charuco_calibration.CHARUCO_SQUARE_LENGTH_M * 1000
    board_h_mm = charuco_calibration.CHARUCO_SQUARES_Y * charuco_calibration.CHARUCO_SQUARE_LENGTH_M * 1000

    pdf_buffer = io.BytesIO()
    c = canvas.Canvas(pdf_buffer, pagesize=A4)
    page_w, page_h = A4

    draw_w, draw_h = board_w_mm * mm, board_h_mm * mm
    x = (page_w - draw_w) / 2
    y = page_h - 30 * mm - draw_h

    c.drawImage(
        ImageReader(io.BytesIO(png_bytes.tobytes())),
        x, y, width=draw_w, height=draw_h,
    )

    c.setFont("Helvetica", 10)
    c.drawCentredString(
        page_w / 2, y - 14 * mm,
        f"ChArUco board: {charuco_calibration.CHARUCO_SQUARES_X}x{charuco_calibration.CHARUCO_SQUARES_Y} squares, "
        f"{charuco_calibration.CHARUCO_SQUARE_LENGTH_M * 1000:.1f}mm squares "
        f"({charuco_calibration.CHARUCO_MARKER_LENGTH_M * 1000:.1f}mm markers), DICT_5X5_250.",
    )
    c.drawCentredString(
        page_w / 2, y - 20 * mm,
        "Print at 100% scale (\"actual size\" — do not \"fit to page\") for accurate calibration.",
    )
    c.showPage()
    c.save()
    pdf_buffer.seek(0)

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=charuco_board_{session_id}.pdf"},
    )


@router.post("/{session_id}/cameras/{camera_id}/calibration/start")
async def start_camera_calibration(
    session_id: UUID,
    camera_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Put one remote camera into ``CALIBRATING`` mode.

    The camera's own capture WS picks this up on its next periodic DB
    sync and starts feeding frames to a fresh ``CharucoCollector``. Status
    is broadcast to the operator dashboard and back to the camera itself.
    """
    camera = await db.get(Camera, camera_id)
    if camera is None or camera.session_id != session_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera {camera_id} not found in session {session_id}",
        )

    if camera.connection_status not in (
        CameraConnectionStatus.CONNECTED.value,
        CameraConnectionStatus.CALIBRATED.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot start calibration from status '{camera.connection_status}'",
        )

    camera.connection_status = CameraConnectionStatus.CALIBRATING.value
    camera.intrinsics_json = None
    await db.commit()
    await db.refresh(camera)

    charuco_calibration.reset_collector(camera_id)

    await session_hub.broadcast(session_id, {
        "type": "status",
        "camera_id": str(camera_id),
        "position": camera.position,
        "value": camera.connection_status,
    })
    await session_hub.broadcast(camera_id, {"type": "status", "value": camera.connection_status})

    return {"status": camera.connection_status, "camera_id": str(camera_id)}


@router.post("/{session_id}/calibration/extrinsic")
async def start_extrinsic_calibration(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run the extrinsic (multi-camera) calibration window.

    Requires every remote camera in the session to already be
    ``CALIBRATED``. Moves them all to ``CALIBRATING_EXTRINSIC`` (each
    camera page prompts "show the board to all cameras"); after
    ``settings.extrinsic_calibration_window_seconds``, buffered detections
    are saved to disk and every camera returns to ``CALIBRATED``.
    """
    session, cameras = await _lookup_session_and_cameras(db, session_id)

    remote_cameras = [c for c in cameras if c.is_remote]
    if not remote_cameras:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No managed cameras configured for this session",
        )

    not_calibrated = [c for c in remote_cameras if c.connection_status != CameraConnectionStatus.CALIBRATED.value]
    if not_calibrated:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "All cameras must be CALIBRATED before extrinsic calibration "
                f"(pending: {[c.position for c in not_calibrated]})"
            ),
        )

    if session_id in _active_tasks:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An operation is already in progress for this session",
        )

    for camera in remote_cameras:
        camera.connection_status = CameraConnectionStatus.CALIBRATING_EXTRINSIC.value
        charuco_calibration.reset_extrinsic_buffer(camera.camera_id)
    await db.commit()

    for camera in remote_cameras:
        await session_hub.broadcast(session_id, {
            "type": "status",
            "camera_id": str(camera.camera_id),
            "position": camera.position,
            "value": camera.connection_status,
        })
        await session_hub.broadcast(camera.camera_id, {"type": "status", "value": camera.connection_status})

    camera_ids = [c.camera_id for c in remote_cameras]
    task = asyncio.create_task(_run_extrinsic_calibration(session_id, camera_ids))
    _active_tasks[session_id] = task

    return {
        "status": "calibrating_extrinsic",
        "session_id": str(session_id),
        "duration_seconds": settings.extrinsic_calibration_window_seconds,
    }


# ── Background coroutines ─────────────────────────────────────────────

async def _run_calibration(
    session_id: UUID, camera_configs: list[dict]
) -> None:
    """Background: calibrate cameras and update session status."""
    try:
        service = CalibrationService()
        await service.calibrate_cameras(session_id, camera_configs)
        logger.info("Calibration completed for session %s", session_id)
    except asyncio.CancelledError:
        logger.info("Calibration cancelled for session %s", session_id)
        raise
    except Exception:
        logger.exception("Calibration failed for session %s", session_id)
    finally:
        _active_tasks.pop(session_id, None)


async def _run_extrinsic_calibration(session_id: UUID, camera_ids: list[UUID]) -> None:
    """Background: wait out the extrinsic-calibration window, then save buffers."""
    try:
        await asyncio.sleep(settings.extrinsic_calibration_window_seconds)

        async with async_session_factory() as db:
            result = await db.execute(select(Camera).where(Camera.camera_id.in_(camera_ids)))
            cameras = result.scalars().all()

            for camera in cameras:
                charuco_calibration.save_extrinsic_buffer(
                    session_id, camera.camera_id, camera.position, settings.storage_path
                )
                camera.connection_status = CameraConnectionStatus.CALIBRATED.value

            session = await db.get(AssessmentSession, session_id)
            if session is not None:
                session.calibration_status = "PENDING_EXTRINSIC"

            await db.commit()

            for camera in cameras:
                await session_hub.broadcast(session_id, {
                    "type": "status",
                    "camera_id": str(camera.camera_id),
                    "position": camera.position,
                    "value": camera.connection_status,
                })
                await session_hub.broadcast(camera.camera_id, {"type": "status", "value": camera.connection_status})

        # Build calibration.toml from the buffered detections + each
        # camera's intrinsics, now that all extrinsic detections are saved.
        try:
            await CalibrationService().calibrate_cameras(session_id)
        except Exception:
            logger.exception("Failed to build calibration.toml for session %s", session_id)

        logger.info("Extrinsic calibration window completed for session %s", session_id)
    except asyncio.CancelledError:
        logger.info("Extrinsic calibration cancelled for session %s", session_id)
        raise
    except Exception:
        logger.exception("Extrinsic calibration failed for session %s", session_id)
    finally:
        _active_tasks.pop(session_id, None)


# ── Endpoints ─────────────────────────────────────────────────────────


@router.post("/{session_id}/calibrate")
async def calibrate_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Trigger ChArUco calibration via CalibrationService.

    Calibration runs **synchronously** (the endpoint waits for completion
    or failure).  Returns ``{"status": "calibrating"}`` while in progress
    and the service updates the session once finished.
    """
    session, cameras = await _lookup_session_and_cameras(db, session_id)

    if session_id in _active_tasks:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An operation is already in progress for this session",
        )

    camera_configs = _camera_configs_from_rows(cameras)

    # Run calibration in background (non-blocking for the HTTP response)
    task = asyncio.create_task(
        _run_calibration(session_id, camera_configs)
    )
    _active_tasks[session_id] = task

    return {"status": "calibrating", "session_id": str(session_id)}


@router.post("/{session_id}/record/start")
async def start_recording(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Start recording for this session.

    Recording is captured live by the WS pose-stream endpoint (which already
    has the camera open and persists ``LandmarkFrame`` rows while the
    session is ``RECORDING``). Returns immediately with
    ``{"status": "recording"}``; call ``/record/stop`` to end it.
    """
    session, cameras = await _lookup_session_and_cameras(db, session_id)

    if session_id in _active_tasks:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An operation is already in progress for this session",
        )

    # Only allow recording from VALIDATED state (the happy path)
    if session.status not in (SessionStatus.VALIDATED, SessionStatus.CREATED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot start recording from '{session.status.value}'. "
                "Session must be CREATED or VALIDATED first."
            ),
        )

    remote_cameras = [c for c in cameras if c.is_remote]
    if remote_cameras:
        not_calibrated = [
            c for c in remote_cameras
            if c.connection_status != CameraConnectionStatus.CALIBRATED.value
        ]
        if not_calibrated:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "All cameras must be CALIBRATED before recording "
                    f"(pending: {[c.position for c in not_calibrated]})"
                ),
            )

    await db.execute(
        delete(LandmarkFrame).where(LandmarkFrame.session_id == session_id)
    )
    session.status = SessionStatus.RECORDING

    for camera in remote_cameras:
        camera.connection_status = CameraConnectionStatus.RECORDING.value

    await db.commit()

    for camera in remote_cameras:
        await session_hub.broadcast(session_id, {
            "type": "status",
            "camera_id": str(camera.camera_id),
            "position": camera.position,
            "value": camera.connection_status,
        })
        await session_hub.broadcast(camera.camera_id, {"type": "status", "value": camera.connection_status})

    return {"status": "recording", "session_id": str(session_id)}


@router.post("/{session_id}/capture/stop")
async def stop_capture(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Release all local camera handles for this session.

    Safe to call at any point — mid-calibration, mid-recording, or after
    the user navigates away.  Does not finalize the session; use
    /record/stop when a completed recording needs finalization.
    """
    session = await db.get(AssessmentSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    if local_camera_capture.is_active(session_id):
        await local_camera_capture.stop_local_capture(session_id)
        return {"stopped": True, "session_id": str(session_id)}

    return {"stopped": False, "session_id": str(session_id)}


@router.post("/{session_id}/record/stop")
async def stop_recording(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Stop an in-progress recording.

    Cancels the background task and advances the session status to
    PROCESSING (or keeps the current status if the task already finished).
    Returns ``{"status": "completed"}``.
    """
    session = await db.get(AssessmentSession, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    result = await db.execute(select(Camera).where(Camera.session_id == session_id))
    cameras = result.scalars().all()
    remote_cameras = [c for c in cameras if c.is_remote]
    local_active = local_camera_capture.is_active(session_id)

    # Handle multi-camera sessions: any mix of remote cameras OR active local
    # capture loops (local-only sessions have no remote_cameras but DO have
    # active capture tasks that hold camera handles and must be stopped here).
    if remote_cameras or local_active:
        if session.status != SessionStatus.RECORDING:
            # Still need to release camera handles even if recording never started
            # (e.g. user navigated away mid-calibration).
            if local_active:
                await local_camera_capture.stop_local_capture(session_id)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No active recording for this session",
            )

        for camera in cameras:
            camera.connection_status = CameraConnectionStatus.DONE.value
        session.status = SessionStatus.PROCESSING
        await db.commit()

        for camera in cameras:
            await session_hub.broadcast(session_id, {
                "type": "status",
                "camera_id": str(camera.camera_id),
                "position": camera.position,
                "value": camera.connection_status,
            })
            await session_hub.broadcast(camera.camera_id, {"type": "status", "value": camera.connection_status})

        # Revoke remote-camera tokens (no-op for local cameras with no token).
        await invalidate_session_tokens(db, session_id)

        # Wait for all local capture loops to flush VideoWriter and commit
        # VideoRecording rows before finalization.
        if local_active:
            await local_camera_capture.stop_local_capture(session_id)

        await finalize_multi_camera_session(session_id, db)

        return {"status": "completed", "session_id": str(session_id)}

    task = _active_tasks.get(session_id)
    if task is None:
        # Single-camera sessions have no background task — the WS pose-stream
        # endpoint records LandmarkFrame rows directly while RECORDING.
        if session.status == SessionStatus.RECORDING:
            session.status = SessionStatus.PROCESSING
            await db.commit()
            await finalize_single_camera_session(session_id, db)
            return {"status": "completed", "session_id": str(session_id)}
        # Session got stuck mid-processing (e.g. a previous run never
        # finished) — retry finalization now.
        if session.status == SessionStatus.PROCESSING:
            await finalize_single_camera_session(session_id, db)
            return {"status": "completed", "session_id": str(session_id)}
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active recording for this session",
        )

    # Cancel the background task
    task.cancel()
    _active_tasks.pop(session_id, None)

    # Advance status (the cancellation handler also tries, but be explicit)
    if session.status == SessionStatus.RECORDING:
        session.status = SessionStatus.PROCESSING
        await db.commit()

    return {"status": "completed", "session_id": str(session_id)}
