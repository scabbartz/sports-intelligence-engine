"""
SIE Pipeline — End-to-End Integration Test (Hermes Task 9.2)
=============================================================
Session creation -> calibration (mocked) -> video processing (mocked
with a synthetic skeleton_3d.npy + center_of_mass.npy) -> metric
calculation -> scoring -> report generation.

The camera-dependent stages (validate_cameras, calibrate_cameras,
record_session, process_landmarks) require real hardware / FreeMoCap
and are mocked here per the blueprint's Hermes Task 9.2: the session
is created directly with calibration_status="VALID" and synthetic
skeleton/COG data is written to local storage in place of the
triangulation output.
"""
import asyncio
import os
import sys
import uuid
from datetime import date

sys.path.insert(0, ".")

from app.core.config import settings
from app.db.session import async_session_factory, engine
from app.models.athlete import Athlete
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.metrics import Metric, Score, Report
from app.tasks.pipeline import (
    compute_metrics_task,
    compute_scores_task,
    generate_report_task,
)
from tests.synthetic_skeleton import write_synthetic_session_data


def _reset_pool() -> None:
    """Drop pooled asyncpg connections bound to a now-closed event loop.

    Each Celery task runs its own ``asyncio.run(...)``, so consecutive
    calls in this script each get a fresh event loop. The shared engine's
    connection pool would otherwise hand out connections tied to a closed
    loop and fail with "Event loop is closed".
    """
    engine.sync_engine.pool = engine.sync_engine.pool.recreate()


async def setup_session() -> uuid.UUID:
    """Create an athlete + squat_assessment session and write synthetic data."""
    async with async_session_factory() as db:
        athlete = Athlete(
            first_name="Synthetic",
            last_name="Athlete",
            sport="Athletics",
            gender="M",
            date_of_birth=date(2005, 1, 1),
        )
        db.add(athlete)
        await db.flush()

        session = AssessmentSession(
            athlete_id=athlete.athlete_id,
            assessment_type="squat_assessment",
            status=SessionStatus.PROCESSING,
            calibration_status="VALID",
            processing_status="MOCKED: synthetic skeleton data (Hermes 9.2)",
        )
        db.add(session)
        await db.commit()

        session_id = session.session_id

    storage_dir = os.path.join(settings.storage_path, str(session_id))
    write_synthetic_session_data(storage_dir)
    print(f"Synthetic data written to {storage_dir}")

    return session_id


async def print_results(session_id: uuid.UUID) -> None:
    from sqlalchemy import select

    async with async_session_factory() as db:
        result = await db.execute(
            select(Metric).where(Metric.session_id == session_id).order_by(Metric.metric_name)
        )
        metrics = result.scalars().all()

        result = await db.execute(
            select(Score).where(Score.session_id == session_id).order_by(Score.score_name)
        )
        scores = result.scalars().all()

        result = await db.execute(
            select(Report).where(Report.session_id == session_id)
        )
        reports = result.scalars().all()

        session = await db.get(AssessmentSession, session_id)

    print("\n--- Metrics ({}) ---".format(len(metrics)))
    for m in metrics:
        value = f"{m.metric_value:.3f}" if m.metric_value is not None else "None"
        print(f"  {m.metric_name:<22} {value:>10} {m.unit:<10} {m.status}")

    print("\n--- Scores ({}) ---".format(len(scores)))
    for s in scores:
        value = f"{s.score_value:.2f}" if s.score_value is not None else "None"
        print(f"  {s.score_name:<22} {value:>8} {s.status}")

    print("\n--- Reports ({}) ---".format(len(reports)))
    for r in reports:
        print(f"  {r.pdf_path}")

    print(f"\nFinal session status: {session.status}")


def main() -> None:
    print("=" * 60)
    print("SIE PIPELINE — END-TO-END TEST (synthetic data)")
    print("=" * 60)

    session_id = asyncio.run(setup_session())
    print(f"Session ID: {session_id}")

    prev = {"session_id": str(session_id), "status": "PROCESSED"}

    _reset_pool()
    print("\n--- compute_metrics_task ---")
    prev = compute_metrics_task(prev)
    print(prev)

    _reset_pool()
    print("\n--- compute_scores_task ---")
    prev = compute_scores_task(prev)
    print(prev)

    _reset_pool()
    print("\n--- generate_report_task ---")
    prev = generate_report_task(prev)
    print(prev)

    _reset_pool()
    asyncio.run(print_results(session_id))

    print("\n" + "=" * 60)
    print("DONE")
    print("=" * 60)


if __name__ == "__main__":
    main()
