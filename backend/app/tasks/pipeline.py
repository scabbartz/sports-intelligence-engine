"""
Celery task chain for the end-to-end assessment pipeline.

validate_cameras -> calibrate_cameras -> record_session
-> process_landmarks -> compute_metrics -> compute_scores
-> generate_report

Each task wraps an existing service and updates the session status
through the state machine: CREATED -> VALIDATED -> RECORDING -> PROCESSING -> COMPLETED (or FAILED).
"""
import asyncio
import logging
import os
import uuid
from dataclasses import replace
from typing import Any

import numpy as np
from celery import chain

from app.celery_app import celery_app
from app.core.config import settings
from app.db.session import async_session_factory
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.camera import Camera
from app.services.camera_manager import CameraManager
from app.metrics.persistence import MetricPersistenceService

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helper: build camera_configs from DB Camera rows
# ---------------------------------------------------------------------------

async def _load_camera_configs(session_id: uuid.UUID) -> list[dict[str, Any]]:
    """Load camera rows for a session and convert to the dict format
    expected by CalibrationService / CaptureService."""
    async with async_session_factory() as db:
        from sqlalchemy import select as sa_select

        result = await db.execute(
            sa_select(Camera).where(Camera.session_id == session_id).order_by(Camera.camera_name)
        )
        cameras = result.scalars().all()

    configs: list[dict[str, Any]] = []
    for cam in cameras:
        # Derive camera index from name (e.g. "Camera-1" -> 0)
        idx = 0
        if cam.camera_name:
            parts = cam.camera_name.rsplit("-", 1)
            if len(parts) == 2 and parts[1].isdigit():
                idx = int(parts[1]) - 1

        w_str, h_str = cam.resolution.lower().split("x") if "x" in cam.resolution.lower() else ("1280", "720")
        configs.append({
            "camera_index": idx,
            "position": cam.position or f"cam{idx}",
            "resolution": cam.resolution,
            "fps": float(cam.fps),
        })
    return configs


# ---------------------------------------------------------------------------
# Helper: update session status
# ---------------------------------------------------------------------------

async def _set_session_status(session_id: uuid.UUID, status: SessionStatus, extra: dict[str, Any] | None = None) -> None:
    """Atomically update the session status (and optional extra fields)."""
    async with async_session_factory() as db:
        from sqlalchemy import update as sa_update

        values: dict[str, Any] = {"status": status}
        if extra:
            values.update(extra)
        await db.execute(
            sa_update(AssessmentSession)
            .where(AssessmentSession.session_id == session_id)
            .values(**values)
        )
        await db.commit()


# ---------------------------------------------------------------------------
# Task 1: validate_cameras
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, name="sie.pipeline.validate_cameras")
def validate_cameras_task(self, payload: dict) -> dict:
    """Validate all session cameras against hardware minimums and sync tolerance.

    Loads camera configs from the DB, opens each camera via OpenCV,
    checks resolution / fps, and runs a multi-camera sync check.
    On success sets session status to VALIDATED.
    """
    import asyncio

    session_id: str = payload["session_id"]
    skip_calibration: bool = payload.get("skip_calibration", False)

    # When skipping calibration, also skip hardware validation so no camera
    # is opened prematurely — just mark the session as VALIDATED and move on.
    if skip_calibration:
        async def _skip() -> dict:
            sid = uuid.UUID(session_id)
            await _set_session_status(sid, SessionStatus.VALIDATED, {"processing_status": "VALIDATION_SKIPPED"})
            logger.info("validate_cameras_task: session %s — validation skipped", session_id)
            return {"session_id": session_id, "status": "VALIDATED", "skip_calibration": True}
        return asyncio.run(_skip())

    async def _run() -> dict:
        sid = uuid.UUID(session_id)
        configs = await _load_camera_configs(sid)

        if not configs:
            raise ValueError(f"No cameras registered for session {session_id}")

        manager = CameraManager()
        indices = [cfg["camera_index"] for cfg in configs]

        errors: list[str] = []
        for idx in indices:
            result = manager.validate_camera(idx)
            if not result["valid"]:
                errors.append(f"Camera {idx}: {'; '.join(result['errors'])}")

        sync_result = manager.validate_all_sync(indices)
        if not sync_result["synced"]:
            errors.append(
                f"Camera sync check failed: max_delta={sync_result['max_delta_ms']}ms "
                f"(tolerance={settings.camera_sync_tolerance_ms}ms)"
            )

        if errors:
            await _set_session_status(
                sid, SessionStatus.INVALID,
                {"processing_status": "VALIDATION_FAILED: " + "; ".join(errors)},
            )
            raise RuntimeError("Camera validation failed: " + "; ".join(errors))

        await _set_session_status(sid, SessionStatus.VALIDATED, {"processing_status": "VALIDATED"})
        logger.info("validate_cameras_task: session %s -> VALIDATED", session_id)
        return {"session_id": session_id, "status": "VALIDATED", "skip_calibration": False}

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Task 2: calibrate_cameras
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, name="sie.pipeline.calibrate_cameras")
def calibrate_cameras_task(self, prev_result: dict) -> dict:
    """Run ChArUco multi-camera calibration via Anipose.

    Skipped (bypassed) when prev_result contains skip_calibration=True.
    """
    import asyncio

    session_id = prev_result["session_id"]
    skip_calibration = prev_result.get("skip_calibration", False)

    if skip_calibration:
        logger.info("calibrate_cameras_task: session %s — calibration skipped", session_id)
        return {"session_id": session_id, "status": "CALIBRATION_SKIPPED", "skip_calibration": True}

    async def _run() -> dict:
        sid = uuid.UUID(session_id)
        configs = await _load_camera_configs(sid)

        from app.services.calibration_service import CalibrationService

        svc = CalibrationService()
        await svc.calibrate_cameras(sid, configs)

        logger.info("calibrate_cameras_task: session %s calibrated", session_id)
        return {"session_id": session_id, "status": "CALIBRATED"}

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Task 3: record_session
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, name="sie.pipeline.record_session")
def record_session_task(self, prev_result: dict) -> dict:
    """Record a multi-camera session for the configured duration.

    Loads camera configs from DB and runs a simultaneous multi-camera
    recording via CaptureService. Sets session status to RECORDING then PROCESSING.
    """
    import asyncio

    async def _run() -> dict:
        session_id = prev_result["session_id"]
        sid = uuid.UUID(session_id)
        configs = await _load_camera_configs(sid)

        from app.services.capture_service import CaptureService

        svc = CaptureService()
        await svc.record_session(sid, configs, duration_seconds=10.0)

        logger.info("record_session_task: session %s recorded", session_id)
        return {"session_id": session_id, "status": "RECORDED", "skip_calibration": prev_result.get("skip_calibration", False)}

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Task 4: process_landmarks (triangulation + post-processing)
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, name="sie.pipeline.process_landmarks")
def process_landmarks_task(self, prev_result: dict) -> dict:
    """Run 3D triangulation and post-processing on recorded videos.

    Downloads calibration data and video files from MinIO, runs
    FreeMoCap triangulation, validates output, and uploads
    skeleton_3d.npy to MinIO. Sets session status to COMPLETED.
    """
    import asyncio

    async def _run() -> dict:
        session_id = prev_result["session_id"]
        sid = uuid.UUID(session_id)

        from app.services.processing_service import ProcessingService

        svc = ProcessingService()
        await svc.process_motion_capture(sid)

        logger.info("process_landmarks_task: session %s processed", session_id)
        return {"session_id": session_id, "status": "PROCESSED"}

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Task 5: compute_metrics
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, name="sie.pipeline.compute_metrics")
def compute_metrics_task(self, prev_result: dict) -> dict:
    """Compute all registered biomechanical metrics from 3D skeleton data.

    Loads skeleton_3d.npy from MinIO (or local storage), runs every
    metric calculator in app.metrics.calculators, validates against
    metric_registry, and persists results to the metrics table.
    """
    import asyncio

    async def _run() -> dict:
        session_id = prev_result["session_id"]
        sid = uuid.UUID(session_id)

        # --- 1. Load skeleton data ---
        npy_path = os.path.join(settings.storage_path, str(sid), "skeleton_3d.npy")
        object_key = f"recordings/{sid}/skeleton_3d.npy"

        if not os.path.exists(npy_path):
            # Try downloading from MinIO
            try:
                from app.services.minio_client import _get_client

                client = _get_client()
                client.fget_object(settings.minio_bucket, object_key, npy_path)
            except Exception as exc:
                raise RuntimeError(
                    f"Cannot load skeleton data for session {session_id}: {exc}"
                ) from exc

        skeleton_3d = np.load(npy_path)
        fps = float(settings.camera_min_fps)

        # --- 2. Run every metric calculator backing metric_registry ---
        from app.metrics.calculators.velocity import CentreOfMassVelocityCalculator
        from app.metrics.calculators.balance import BodySwayCalculator, COGStabilityCalculator
        from app.metrics.calculators.jump import JumpFlightTimeCalculator
        from app.metrics.calculators.squat_depth import SquatDepthCalculator
        from app.metrics.calculators.gait import StrideLengthCalculator, CadenceCalculator
        from app.metrics.calculators.anthropometry import HeightCalculator
        from app.metrics.calculators.stability import HipStabilityCalculator
        from app.metrics.calculators.alignment import KneeAlignmentCalculator
        from app.metrics.calculators.joint_angle import (
            KneeAngleCalculator, HipAngleCalculator, TrunkAngleCalculator,
        )
        from app.metrics.calculators.canoe import (
            TorsoRotationCalculator, ShoulderMobilityCalculator, StrokeSymmetryCalculator,
        )

        calculators = [
            KneeAngleCalculator(side="left"),
            KneeAngleCalculator(side="right"),
            HipAngleCalculator(side="left"),
            HipAngleCalculator(side="right"),
            TrunkAngleCalculator(),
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
                result = calc.calculate(skeleton_3d, fps, session_id)
                metric_results.append(result)
            except Exception as exc:
                logger.warning(
                    "Metric calculator %s failed for session %s: %s",
                    type(calc).__name__, session_id, exc,
                )

        # KneeAlignmentCalculator reports "knee_alignment_left"/"_right", but
        # metric_registry defines a single "knee_alignment" metric (used by
        # the single-leg-squat assessment). Compute the left-side result and
        # remap it to the registry's generic metric_id.
        try:
            knee_alignment_result = KneeAlignmentCalculator(side="left").calculate(skeleton_3d, fps, session_id)
            metric_results.append(replace(knee_alignment_result, metric_id="knee_alignment"))
        except Exception as exc:
            logger.warning(
                "Metric calculator KneeAlignmentCalculator failed for session %s: %s",
                session_id, exc,
            )

        # --- 3. Persist metrics ---
        if metric_results:
            async with async_session_factory() as db:
                persistence = MetricPersistenceService()
                await persistence.save_metrics(session_id, metric_results, db)

        logger.info(
            "compute_metrics_task: session %s -> %d metric(s) computed",
            session_id, len(metric_results),
        )
        return {"session_id": session_id, "status": "METRICS_COMPUTED", "metric_count": len(metric_results)}

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Task 6: compute_scores
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, name="sie.pipeline.compute_scores")
def compute_scores_task(self, prev_result: dict) -> dict:
    """Compute normalised scores (0-100) from session metrics.

    Loads the session's metrics, looks up score formulas in
    score_registry for the assessment type, instantiates scorers,
    and persists Score rows.  Marks session COMPLETED if all OK.
    """
    import asyncio

    async def _run() -> dict:
        session_id = prev_result["session_id"]
        sid = uuid.UUID(session_id)

        async with async_session_factory() as db:
            from sqlalchemy import select as sa_select

            # Load session to get assessment_type
            result = await db.execute(
                sa_select(AssessmentSession).where(AssessmentSession.session_id == sid)
            )
            session = result.scalar_one_or_none()
            if session is None:
                raise ValueError(f"Session {session_id} not found")

            assessment_type = session.assessment_type

            from app.analytics.scoring_engine import ScoringEngine

            engine = ScoringEngine()
            await engine.compute_scores(session_id, assessment_type, db)

        logger.info("compute_scores_task: session %s scores computed", session_id)
        return {"session_id": session_id, "status": "SCORES_COMPUTED"}

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# Task 7: generate_report
# ---------------------------------------------------------------------------

@celery_app.task(bind=True, name="sie.pipeline.generate_report")
def generate_report_task(self, prev_result: dict) -> dict:
    """Generate a PDF assessment report with benchmark comparisons.

    Loads session, athlete, metrics, and scores from DB, runs
    benchmark comparison, builds a narrative, generates a PDF
    via ReportLab, uploads to MinIO, and persists a Report row.
    """
    import asyncio

    async def _run() -> dict:
        session_id = prev_result["session_id"]
        sid = uuid.UUID(session_id)

        async with async_session_factory() as db:
            from app.services.report_service import ReportService

            svc = ReportService(db)
            object_key = await svc.generate_report(sid)

        logger.info(
            "generate_report_task: session %s report -> %s",
            session_id, object_key,
        )
        return {"session_id": session_id, "status": "COMPLETED", "report_key": object_key}

    return asyncio.run(_run())


# ---------------------------------------------------------------------------
# The full pipeline chain
# ---------------------------------------------------------------------------

pipeline_chain = chain(
    validate_cameras_task.s(),
    calibrate_cameras_task.s(),
    record_session_task.s(),
    process_landmarks_task.s(),
    compute_metrics_task.s(),
    compute_scores_task.s(),
    generate_report_task.s(),
)
