"""
Celery application and task definitions for the SIE FreeMoCap pipeline.
"""
import uuid
import logging

from celery import Celery

from app.core.config import settings

logger = logging.getLogger(__name__)

celery_app = Celery(
    "sie_pipeline",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    imports=["app.tasks.pipeline"],
)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------


@celery_app.task(bind=True, name="sie.calibrate_cameras")
def calibrate_cameras(self, session_id: str, camera_configs: list[dict]) -> dict:
    """Run ChArUco calibration for a session via Anipose."""
    import asyncio
    from app.services.calibration_service import CalibrationService

    logger.info("Task calibrate_cameras: session=%s", session_id)
    svc = CalibrationService()
    try:
        asyncio.run(svc.calibrate_cameras(uuid.UUID(session_id), camera_configs))
        return {"status": "VALID", "session_id": session_id}
    except Exception as exc:
        logger.exception("calibrate_cameras failed")
        return {"status": "FAILED", "error": str(exc)}


@celery_app.task(bind=True, name="sie.record_session")
def record_session(
    self,
    session_id: str,
    camera_configs: list[dict],
    duration_seconds: float = 10.0,
) -> dict:
    """Record a multi-camera session."""
    import asyncio
    from app.services.capture_service import CaptureService

    logger.info("Task record_session: session=%s, duration=%s", session_id, duration_seconds)
    svc = CaptureService()
    try:
        asyncio.run(
            svc.record_session(
                uuid.UUID(session_id), camera_configs, duration_seconds
            )
        )
        return {"status": "RECORDED", "session_id": session_id}
    except Exception as exc:
        logger.exception("record_session failed")
        return {"status": "FAILED", "error": str(exc)}


@celery_app.task(bind=True, name="sie.process_motion_capture")
def process_motion_capture(self, session_id: str) -> dict:
    """Run 3D triangulation and post-processing."""
    import asyncio
    from app.services.processing_service import ProcessingService

    logger.info("Task process_motion_capture: session=%s", session_id)
    svc = ProcessingService()
    try:
        asyncio.run(svc.process_motion_capture(uuid.UUID(session_id)))
        return {"status": "COMPLETED", "session_id": session_id}
    except Exception as exc:
        logger.exception("process_motion_capture failed")
        return {"status": "FAILED", "error": str(exc)}


@celery_app.task(bind=True, name="sie.calculate_metrics")
def calculate_metrics(self, session_id: str) -> dict:
    """Calculate all registered metrics for a completed session.

    Placeholder — actual implementation lives in app/metrics/.
    """
    logger.info("Task calculate_metrics: session=%s", session_id)
    # TODO: Wire up metric calculator registry
    return {"status": "PENDING", "session_id": session_id}


@celery_app.task(bind=True, name="sie.compute_scores")
def compute_scores(self, session_id: str) -> dict:
    """Compute normalised scores from session metrics.

    Placeholder — actual implementation lives in app/metrics/.
    """
    logger.info("Task compute_scores: session=%s", session_id)
    # TODO: Wire up score calculator registry
    return {"status": "PENDING", "session_id": session_id}


@celery_app.task(bind=True, name="sie.generate_report")
def generate_report(self, session_id: str) -> dict:
    """Generate an assessment report for the session.

    Placeholder — actual implementation lives in app/metrics/.
    """
    logger.info("Task generate_report: session=%s", session_id)
    # TODO: Wire up report generator
    return {"status": "PENDING", "session_id": session_id}
