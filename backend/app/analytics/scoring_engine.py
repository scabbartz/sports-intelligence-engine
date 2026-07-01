"""
ScoringEngine — orchestrates score computation for a completed session.

Loads all session metrics, looks up score formulas in score_registry,
instantiates the appropriate scorer, and persists Score rows.
"""

import importlib
import logging
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.metrics import Score, Metric
from app.models.registry import ScoreRegistry
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.analytics.scoring import BaseScorer

logger = logging.getLogger(__name__)


class ScoringEngine:
    """Computes and persists session scores from raw metrics."""

    async def compute_scores(
        self,
        session_id: str,
        assessment_type: str,
        db: AsyncSession,
    ) -> None:
        """Run all score formulas for the given session and assessment type.

        Parameters
        ----------
        session_id : str
            UUID of the assessment session.
        assessment_type : str
            Assessment type ID (e.g. 'squat', 'sprint', 'canoe').
        db : AsyncSession
            Active database session.
        """
        # 1. Load all metrics for the session into a dict
        metrics_result = await db.execute(
            select(Metric.metric_name, Metric.metric_value)
            .where(Metric.session_id == session_id)
            .where(Metric.status == "OK")
        )
        metrics_dict: dict[str, float] = {}
        for row in metrics_result.fetchall():
            if row[1] is not None:
                metrics_dict[row[0]] = float(row[1])

        logger.info(
            "ScoringEngine: loaded %d OK metrics for session %s.",
            len(metrics_dict),
            session_id,
        )

        # 2. Query score_registry for this assessment_type
        registry_result = await db.execute(
            select(ScoreRegistry).where(
                ScoreRegistry.assessment_type == assessment_type
            )
        )
        score_rows = registry_result.scalars().all()

        if not score_rows:
            logger.info(
                "ScoringEngine: no score formulas registered for assessment_type '%s'.",
                assessment_type,
            )
            return

        all_ok = True

        # 3. For each score formula, compute and persist
        for sr in score_rows:
            scorer = self._instantiate_scorer(sr)
            if scorer is None:
                logger.error(
                    "ScoringEngine: could not instantiate scorer '%s' for score '%s'.",
                    sr.scorer_class,
                    sr.score_id,
                )
                all_ok = False
                continue

            result = scorer.compute(metrics_dict)

            if result is None:
                # Missing metrics -> DATA_NOT_AVAILABLE
                score = Score(
                    session_id=session_id,
                    score_name=sr.score_id,
                    score_value=None,
                    status="DATA_NOT_AVAILABLE",
                )
                all_ok = False
                logger.warning(
                    "ScoringEngine: score '%s' -> DATA_NOT_AVAILABLE.",
                    sr.score_id,
                )
            else:
                score = Score(
                    session_id=session_id,
                    score_name=sr.score_id,
                    score_value=result,
                    status="OK",
                )
                logger.info(
                    "ScoringEngine: score '%s' = %.2f.",
                    sr.score_id,
                    result,
                )

            db.add(score)

        await db.commit()

        # 4. If all scores computed OK, mark session COMPLETED
        if all_ok and len(score_rows) > 0:
            await db.execute(
                update(AssessmentSession)
                .where(AssessmentSession.session_id == session_id)
                .values(status=SessionStatus.COMPLETED)
            )
            await db.commit()
            logger.info(
                "ScoringEngine: session %s marked COMPLETED.",
                session_id,
            )
        else:
            logger.info(
                "ScoringEngine: session %s has DATA_NOT_AVAILABLE scores — "
                "not marking COMPLETED.",
                session_id,
            )

    def _instantiate_scorer(self, sr: ScoreRegistry) -> Optional[BaseScorer]:
        """Dynamically import and instantiate the scorer class.

        Parameters
        ----------
        sr : ScoreRegistry
            Registry row with scorer_class, formula_config, output_range.

        Returns
        -------
        Optional[BaseScorer]
            Instantiated scorer or None on failure.
        """
        class_path: str = sr.scorer_class  # e.g. "app.analytics.scoring.WeightedAverageScorer"

        try:
            module_path, class_name = class_path.rsplit(".", 1)
            module = importlib.import_module(module_path)
            scorer_cls = getattr(module, class_name)
        except (ValueError, ImportError, AttributeError) as exc:
            logger.error(
                "ScoringEngine: failed to import '%s': %s",
                class_path,
                exc,
            )
            return None

        try:
            return scorer_cls(
                formula_config=sr.formula_config,
                output_range_min=sr.output_range_min,
                output_range_max=sr.output_range_max,
            )
        except Exception as exc:
            logger.error(
                "ScoringEngine: failed to instantiate '%s': %s",
                class_path,
                exc,
            )
            return None
