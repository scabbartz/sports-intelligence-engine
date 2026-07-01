"""
MultiCameraFinalizer — finalizes a remote multi-camera FreeMoCap session.

Triangulates the per-camera 2D landmark streams into a 3D skeleton (via
``ProcessingService``), runs the full metric/score pipeline against it, and
marks the session COMPLETED.
"""

import logging
from dataclasses import replace
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.scoring_engine import ScoringEngine
from app.metrics.calculators.alignment import KneeAlignmentCalculator
from app.metrics.calculators.anthropometry import HeightCalculator
from app.metrics.calculators.balance import BodySwayCalculator, COGStabilityCalculator
from app.metrics.calculators.canoe import (
    ShoulderMobilityCalculator,
    StrokeSymmetryCalculator,
    TorsoRotationCalculator,
)
from app.metrics.calculators.gait import CadenceCalculator, StrideLengthCalculator
from app.metrics.calculators.joint_angle import (
    HipAngleCalculator,
    KneeAngleCalculator,
    TrunkAngleCalculator,
)
from app.metrics.calculators.jump import JumpFlightTimeCalculator
from app.metrics.calculators.squat_depth import SquatDepthCalculator
from app.metrics.calculators.stability import HipStabilityCalculator
from app.metrics.calculators.velocity import CentreOfMassVelocityCalculator
from app.metrics.persistence import MetricPersistenceService
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.services.processing_service import ProcessingService, _STREAM_FPS

logger = logging.getLogger(__name__)


async def finalize_multi_camera_session(session_id: UUID, db: AsyncSession) -> None:
    """Triangulate, compute metrics/scores, and complete a multi-camera session."""
    session = await db.get(AssessmentSession, session_id)
    if session is None:
        logger.warning("finalize_multi_camera_session: session %s not found", session_id)
        return

    try:
        skeleton_3d = await ProcessingService().process_motion_capture(session_id)
    except Exception as exc:
        logger.exception("finalize_multi_camera_session: processing failed for session %s", session_id)
        session.status = SessionStatus.FAILED
        session.processing_status = str(exc)[:256]
        await db.commit()
        return

    session_id_str = str(session_id)
    fps = _STREAM_FPS

    calculators = [
        KneeAngleCalculator(side="left"),
        KneeAngleCalculator(side="right"),
        HipAngleCalculator(side="left"),
        HipAngleCalculator(side="right"),
        # World frame = ChArUco board frame with the board flat on the
        # ground during extrinsic calibration, so "up" is +Z (not the 2D
        # pipeline's default -Y).
        TrunkAngleCalculator(vertical_axis=(0.0, 0.0, 1.0)),
        SquatDepthCalculator(),
        HipStabilityCalculator(),
        JumpFlightTimeCalculator(output="flight_time"),
        JumpFlightTimeCalculator(output="height"),
        StrideLengthCalculator(),
        CadenceCalculator(),
        BodySwayCalculator(),
        COGStabilityCalculator(),
        TorsoRotationCalculator(),
        ShoulderMobilityCalculator(),
        StrokeSymmetryCalculator(),
        HeightCalculator(),
        CentreOfMassVelocityCalculator(),
    ]

    metric_results = []
    for calc in calculators:
        try:
            metric_results.append(calc.calculate(skeleton_3d, fps, session_id_str))
        except Exception:
            logger.warning(
                "Metric calculator %s failed for session %s",
                type(calc).__name__, session_id, exc_info=True,
            )

    # KneeAlignmentCalculator reports "knee_alignment_left"/"_right", but
    # metric_registry defines a single "knee_alignment" metric (used by the
    # squat assessment's stability score). Compute the left-side result and
    # remap it to the registry's generic metric_id.
    try:
        knee_alignment_result = KneeAlignmentCalculator(side="left").calculate(skeleton_3d, fps, session_id_str)
        metric_results.append(replace(knee_alignment_result, metric_id="knee_alignment"))
    except Exception:
        logger.warning(
            "Metric calculator KneeAlignmentCalculator failed for session %s",
            session_id, exc_info=True,
        )

    if metric_results:
        await MetricPersistenceService().save_metrics(session_id_str, metric_results, db)

    await ScoringEngine().compute_scores(session_id_str, session.assessment_type, db)

    session = await db.get(AssessmentSession, session_id)
    if session.status != SessionStatus.COMPLETED:
        session.status = SessionStatus.COMPLETED
        await db.commit()

    logger.info(
        "finalize_multi_camera_session: session %s -> COMPLETED (%d metric(s), %d frames)",
        session_id, len(metric_results), skeleton_3d.shape[0],
    )
