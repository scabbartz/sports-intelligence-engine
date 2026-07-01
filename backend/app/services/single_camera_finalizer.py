"""
SingleCameraFinalizer — finalizes a single-camera (2D MediaPipe) session.

Reads the per-frame landmarks persisted by the live WebSocket stream
(``LandmarkFrame`` rows), runs the joint-angle calculators that are
meaningful for 2D data, persists metrics + scores, and marks the
session COMPLETED.
"""

import logging
from uuid import UUID

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.scoring_engine import ScoringEngine
from app.metrics.calculators.joint_angle import (
    HipAngleCalculator,
    KneeAngleCalculator,
    TrunkAngleCalculator,
)
from app.metrics.persistence import MetricPersistenceService
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.camera import LandmarkFrame

logger = logging.getLogger(__name__)

# Approximate frame rate of the live WebSocket pose stream.
_STREAM_FPS = 7.0


async def finalize_single_camera_session(session_id: UUID, db: AsyncSession) -> None:
    """Compute metrics/scores from buffered landmark frames and complete the session."""
    result = await db.execute(
        select(LandmarkFrame)
        .where(LandmarkFrame.session_id == session_id)
        .order_by(LandmarkFrame.frame_number)
    )
    frames = result.scalars().all()

    session = await db.get(AssessmentSession, session_id)
    if session is None:
        logger.warning("finalize_single_camera_session: session %s not found", session_id)
        return

    if not frames:
        session.status = SessionStatus.FAILED
        session.processing_status = (
            "No pose data captured during recording. Keep the live view open "
            "while recording so the skeleton can be tracked."
        )
        await db.commit()
        return

    skeleton = np.zeros((len(frames), 33, 4), dtype=np.float64)
    for i, frame in enumerate(frames):
        landmarks = frame.landmark_data_json.get("landmarks") or []
        if len(landmarks) != 33:
            continue
        skeleton[i] = np.array(landmarks, dtype=np.float64)

    calculators = [
        KneeAngleCalculator(side="left"),
        KneeAngleCalculator(side="right"),
        HipAngleCalculator(side="left"),
        HipAngleCalculator(side="right"),
        TrunkAngleCalculator(),
    ]
    metric_results = [
        calc.calculate(skeleton, _STREAM_FPS, str(session_id)) for calc in calculators
    ]

    await MetricPersistenceService().save_metrics(str(session_id), metric_results, db)

    await ScoringEngine().compute_scores(str(session_id), session.assessment_type, db)

    # Squat-type score formulas need squat_depth/knee_alignment, which require
    # true 3D data and are never available from a single 2D camera — so
    # ScoringEngine's all-formulas-succeed gate would leave this session stuck
    # in PROCESSING forever. For the single-camera MVP, "recording finished and
    # available metrics computed" is the definition of done; unmet scores show
    # as "Not Available" in the UI/report.
    session = await db.get(AssessmentSession, session_id)
    if session.status != SessionStatus.COMPLETED:
        session.status = SessionStatus.COMPLETED
        await db.commit()

    logger.info(
        "finalize_single_camera_session: session %s -> COMPLETED (%d frames)",
        session_id, len(frames),
    )
