"""
Sessions API — create, list, get, and manage assessment sessions.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.athlete import Athlete
from app.models.registry import AssessmentLibrary
from app.models.camera import Camera, LandmarkFrame
from app.schemas.session import (
    SessionCreate,
    SessionResponse,
    SessionDetailResponse,
    SessionStatusUpdate,
    CameraResponse,
    LandmarkFrameMetricsResponse,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])

# Allowed state transitions (linear flow)
_VALID_TRANSITIONS: dict[SessionStatus, list[SessionStatus]] = {
    SessionStatus.CREATED: [SessionStatus.VALIDATED],
    SessionStatus.VALIDATED: [SessionStatus.RECORDING],
    SessionStatus.RECORDING: [SessionStatus.PROCESSING],
    SessionStatus.PROCESSING: [SessionStatus.COMPLETED],
    # Terminal states that should not advance:
    SessionStatus.COMPLETED: [],
    SessionStatus.FAILED: [],
    SessionStatus.INVALID: [],
}

# Non-terminal states can also transition to FAILED or INVALID
for st in (SessionStatus.CREATED, SessionStatus.VALIDATED, SessionStatus.RECORDING, SessionStatus.PROCESSING):
    _VALID_TRANSITIONS[st].extend([SessionStatus.FAILED, SessionStatus.INVALID])


def _next_allowed(current: SessionStatus) -> list[str]:
    """Return the list of allowed target statuses from *current* (as string names)."""
    allowed = _VALID_TRANSITIONS.get(current, [])
    return [s.value for s in allowed]


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: SessionCreate,
    db: AsyncSession = Depends(get_db),
) -> AssessmentSession:
    """Create a new assessment session.

    Validates that *assessment_type* exists in `assessment_library` and is active.
    Optionally creates Camera rows if *camera_configs* is provided.
    """
    # Validate assessment_type
    result = await db.execute(
        select(AssessmentLibrary).where(
            AssessmentLibrary.assessment_id == payload.assessment_type,
            AssessmentLibrary.is_active.is_(True),
        )
    )
    assessment = result.scalar_one_or_none()
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Assessment type '{payload.assessment_type}' not found or is inactive",
        )

    # Create session
    session = AssessmentSession(
        athlete_id=payload.athlete_id,
        assessment_type=payload.assessment_type,
        operator_id=payload.operator_id,
        status=SessionStatus.CREATED,
    )
    db.add(session)
    await db.flush()  # assign session.session_id before referencing it below

    # Optionally create camera rows
    if payload.camera_configs:
        for cfg in payload.camera_configs:
            camera = Camera(
                session_id=session.session_id,
                camera_name=cfg.camera_name,
                position=cfg.position,
                serial_number=cfg.serial_number,
                resolution=cfg.resolution,
                fps=cfg.fps,
            )
            db.add(camera)

    await db.commit()
    await db.refresh(session)

    athlete = await db.get(Athlete, session.athlete_id)
    session.athlete_name = f"{athlete.first_name} {athlete.last_name}" if athlete else None
    session.assessment_name = assessment.assessment_name
    return session


@router.get("", response_model=list[SessionResponse])
async def list_sessions(
    athlete_id: UUID | None = Query(None, description="Filter by athlete"),
    status_filter: str | None = Query(None, alias="status", description="Filter by session status"),
    db: AsyncSession = Depends(get_db),
) -> list[AssessmentSession]:
    """List assessment sessions, optionally filtered by athlete and/or status."""
    stmt = select(AssessmentSession).order_by(AssessmentSession.created_at.desc())

    if athlete_id:
        stmt = stmt.where(AssessmentSession.athlete_id == athlete_id)
    if status_filter:
        stmt = stmt.where(AssessmentSession.status == status_filter)

    result = await db.execute(stmt)
    sessions = result.scalars().all()
    await _attach_display_names(db, sessions)
    return sessions


@router.get("/{session_id}", response_model=SessionDetailResponse)
async def get_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> AssessmentSession:
    """Get a single session with its cameras, recordings, metrics, and scores."""
    stmt = (
        select(AssessmentSession)
        .where(AssessmentSession.session_id == session_id)
        .options(
            selectinload(AssessmentSession.cameras),
            selectinload(AssessmentSession.recordings),
            selectinload(AssessmentSession.metrics),
            selectinload(AssessmentSession.scores),
        )
    )
    result = await db.execute(stmt)
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )
    await _attach_display_names(db, [session])
    return session


@router.get("/{session_id}/landmark-frames", response_model=list[LandmarkFrameMetricsResponse])
async def get_landmark_frames(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[LandmarkFrame]:
    """Return per-frame joint-angle metrics captured during live streaming.

    Drops the bulky ``landmarks`` array, returning only the lightweight
    ``metrics`` dict computed for each frame.
    """
    result = await db.execute(
        select(LandmarkFrame)
        .where(LandmarkFrame.session_id == session_id)
        .order_by(LandmarkFrame.frame_number)
    )
    frames = result.scalars().all()
    return [
        LandmarkFrameMetricsResponse(
            frame_number=f.frame_number,
            timestamp=f.timestamp,
            metrics=f.landmark_data_json.get("metrics") or {},
        )
        for f in frames
    ]


async def _attach_display_names(db: AsyncSession, sessions: list[AssessmentSession]) -> None:
    """Populate ``athlete_name`` and ``assessment_name`` on each session in-place.

    These are not ORM columns; SessionResponse picks them up via getattr
    since Pydantic's from_attributes mode reads arbitrary instance attributes.
    """
    if not sessions:
        return

    athlete_ids = {s.athlete_id for s in sessions}
    assessment_types = {s.assessment_type for s in sessions}

    athletes_result = await db.execute(
        select(Athlete).where(Athlete.athlete_id.in_(athlete_ids))
    )
    athlete_names = {
        a.athlete_id: f"{a.first_name} {a.last_name}" for a in athletes_result.scalars().all()
    }

    assessments_result = await db.execute(
        select(AssessmentLibrary).where(AssessmentLibrary.assessment_id.in_(assessment_types))
    )
    assessment_names = {
        a.assessment_id: a.assessment_name for a in assessments_result.scalars().all()
    }

    for s in sessions:
        s.athlete_name = athlete_names.get(s.athlete_id)
        s.assessment_name = assessment_names.get(s.assessment_type)


@router.patch("/{session_id}/status", response_model=SessionResponse)
async def update_session_status(
    session_id: UUID,
    payload: SessionStatusUpdate,
    db: AsyncSession = Depends(get_db),
) -> AssessmentSession:
    """Update a session's status, enforcing the state machine.

    Forward flow: CREATED -> VALIDATED -> RECORDING -> PROCESSING -> COMPLETED
    Any non-terminal state can also transition to FAILED or INVALID.
    """
    result = await db.execute(
        select(AssessmentSession).where(AssessmentSession.session_id == session_id)
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    allowed = _next_allowed(session.status)
    if payload.status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot transition from '{session.status.value}' to '{payload.status}'. "
                f"Allowed: {allowed}"
            ),
        )

    session.status = SessionStatus(payload.status)
    await db.commit()
    await db.refresh(session)
    return session
