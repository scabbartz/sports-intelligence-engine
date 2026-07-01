"""
MetricPersistenceService — validates metrics against the registry gate,
then persists them to the ``metrics`` table.

Every metric created here MUST have a corresponding row in metric_registry.
Metrics that don't pass the registry check are skipped with a warning.
"""

import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.registry import MetricRegistry
from app.models.metrics import Metric
from app.metrics.base import MetricResult

logger = logging.getLogger(__name__)


class MetricPersistenceService:
    """Persists MetricResult objects after validating against metric_registry."""

    async def save_metrics(
        self,
        session_id: str,
        metric_results: list[MetricResult],
        db: AsyncSession,
    ) -> None:
        """Validate each MetricResult against the registry and persist valid ones.

        Parameters
        ----------
        session_id : str
            UUID of the assessment session.
        metric_results : list[MetricResult]
            Results from the metric calculators.
        db : AsyncSession
            Active database session.
        """
        # Pre-fetch known metric IDs from the registry
        result = await db.execute(select(MetricRegistry.metric_id))
        known_ids: set[str] = {row[0] for row in result.fetchall()}

        persisted = 0
        skipped = 0

        for mr in metric_results:
            if mr.metric_id not in known_ids:
                logger.warning(
                    "Metric '%s' is not in metric_registry — skipping persistence.",
                    mr.metric_id,
                )
                skipped += 1
                continue

            frame_start, frame_end = mr.frame_range if mr.frame_range else (None, None)

            metric = Metric(
                session_id=session_id,
                metric_name=mr.metric_id,
                metric_value=mr.value if mr.status == "OK" else None,
                unit=mr.unit,
                status=mr.status,
                frame_start=frame_start,
                frame_end=frame_end,
            )
            db.add(metric)
            persisted += 1

        # Commit all changes in a single transaction
        if persisted > 0 or skipped > 0:
            await db.commit()
            logger.info(
                "MetricPersistenceService: persisted %d metrics, skipped %d (session %s).",
                persisted,
                skipped,
                session_id,
            )
