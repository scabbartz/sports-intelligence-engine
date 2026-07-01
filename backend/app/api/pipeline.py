"""
Pipeline API — full end-to-end assessment pipeline endpoint.

POST /pipeline/run creates a session, configures cameras, and returns
immediately. The Celery chain handles: validate -> calibrate -> record
-> process -> metrics -> scores -> report.
"""
from uuid import UUID
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.registry import AssessmentLibrary
from app.models.camera import Camera
from app.models.athlete import Athlete
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class PipelineRunRequest(BaseModel):
    athlete_id: UUID = Field(..., description="UUID of the athlete to assess")
    assessment_type: str = Field(
        ...,
        max_length=64,
        description="Assessment type ID (must exist in assessment_library and be active)",
    )
    camera_indices: list[int] = Field(
        default_factory=lambda: [0, 1, 2],
        description="Indices of cameras to use (default: [0, 1, 2])",
    )
    skip_calibration: bool = Field(
        default=False,
        description="Skip ChArUco calibration step (useful for testing)",
    )


class PipelineRunResponse(BaseModel):
    session_id: UUID
    athlete_id: UUID
    assessment_type: str
    camera_ids: list[UUID]
    status: str
    message: str


# ---------------------------------------------------------------------------
# Default camera positions (cycling through indices)
# ---------------------------------------------------------------------------

_DEFAULT_POSITIONS = ["Front", "Left", "Right", "Rear", "Overhead"]


def _default_resolution() -> str:
    return f"{settings.camera_min_resolution_width}x{settings.camera_min_resolution_height}"


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.post(
    "/run",
    response_model=PipelineRunResponse,
    status_code=status.HTTP_201_CREATED,
)
async def pipeline_run(
    payload: PipelineRunRequest,
    db: AsyncSession = Depends(get_db),
) -> PipelineRunResponse:
    """
    Full end-to-end pipeline: create session, configure cameras, return session_id.

    The Celery chain will subsequently handle:
      1. validate  — camera validation
      2. calibrate — multi-camera calibration
      3. record    — video recording
      4. process   — landmark extraction
      5. metrics   — metric computation
      6. scores    — scoring
      7. report    — PDF generation

    This endpoint only creates the session and camera configs,
    then returns immediately with status=CREATED.
    """
    # 1. Validate athlete exists
    athlete_result = await db.execute(
        select(Athlete).where(Athlete.athlete_id == payload.athlete_id)
    )
    athlete = athlete_result.scalar_one_or_none()
    if athlete is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Athlete {payload.athlete_id} not found",
        )

    # 2. Validate assessment_type exists and is active
    assessment_result = await db.execute(
        select(AssessmentLibrary).where(
            AssessmentLibrary.assessment_id == payload.assessment_type,
            AssessmentLibrary.is_active.is_(True),
        )
    )
    assessment = assessment_result.scalar_one_or_none()
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Assessment type '{payload.assessment_type}' not found or is inactive",
        )

    # 3. Create session
    session = AssessmentSession(
        athlete_id=payload.athlete_id,
        assessment_type=payload.assessment_type,
        status=SessionStatus.CREATED,
    )
    db.add(session)
    await db.flush()  # get session_id without committing

    # 4. Create camera configs from detected cameras (using indices)
    camera_ids: list[UUID] = []
    for idx in payload.camera_indices:
        position = _DEFAULT_POSITIONS[idx % len(_DEFAULT_POSITIONS)]
        camera = Camera(
            session_id=session.session_id,
            camera_name=f"Camera-{idx+1}",
            position=position,
            serial_number=None,
            resolution=_default_resolution(),
            fps=settings.camera_min_fps,
        )
        db.add(camera)
        await db.flush()
        camera_ids.append(camera.camera_id)

    # 5. Commit everything
    await db.commit()

    # ------------------------------------------------------------------
    # Dispatch the Celery chain (non-blocking, try/except to not block session creation)
    #
    # Skipped when camera_ids is empty — this is the "Remote multi-camera"
    # mode, where cameras are added afterwards via
    # POST /sessions/{id}/cameras/connections and the operator drives the
    # session from sessions/{id}/capture rather than the Celery chain.
    # ------------------------------------------------------------------
    if camera_ids:
        try:
            from app.tasks.pipeline import pipeline_chain
            pipeline_chain.delay({
                "session_id": str(session.session_id),
                "skip_calibration": payload.skip_calibration,
            })
        except Exception as exc:
            logger.warning("Celery dispatch skipped: %s", exc)

    return PipelineRunResponse(
        session_id=session.session_id,
        athlete_id=payload.athlete_id,
        assessment_type=payload.assessment_type,
        camera_ids=camera_ids,
        status=SessionStatus.CREATED.value,
        message=(
            f"Session created with {len(camera_ids)} camera(s). "
            "The Celery chain (validate → calibrate → record → process → metrics → scores → report) "
            "will execute asynchronously."
        ),
    )
