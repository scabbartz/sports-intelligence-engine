"""
Benchmark Engine — database-only lookups, no synthesis, no interpolation.

Compares an athlete's session metrics against the Benchmark table
using exact matches on sport, gender, age_group, and metric_name.
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.metrics import Benchmark
from app.models.assessment_session import AssessmentSession
from app.models.athlete import Athlete


def _compute_age_group(dob: date) -> str:
    """
    Compute age group from date of birth.

    U12:  < 12 years
    U14:  12-13 years
    U16:  14-15 years
    U18:  16-17 years
    Senior: 18+ years
    """
    today = date.today()
    age = (
        today.year
        - dob.year
        - ((today.month, today.day) < (dob.month, dob.day))
    )
    if age < 12:
        return "U12"
    elif age <= 13:
        return "U14"
    elif age <= 15:
        return "U16"
    elif age <= 17:
        return "U18"
    else:
        return "Senior"


class BenchmarkService:
    """
    Service for comparing athlete metrics against population benchmarks.

    Rules (never violated):
    - Never generate, estimate, or interpolate benchmark values.
    - Never assume statistical distribution.
    - Only return data that exists in the Benchmark table.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def compare(self, session: AssessmentSession) -> list[dict]:
        """
        Compare all metrics and scores in *session* against the Benchmark table.

        Returns a list of comparison dicts, one per metric/score.
        """
        athlete = session.athlete
        if athlete is None:
            # Reload athlete if not eagerly loaded
            result = await self.db.execute(
                select(Athlete).where(Athlete.athlete_id == session.athlete_id)
            )
            athlete = result.scalar_one_or_none()

        if athlete is None:
            return [
                {
                    "metric_name": "N/A",
                    "athlete_value": None,
                    "unit": None,
                    "benchmark_median": None,
                    "benchmark_p25": None,
                    "benchmark_p75": None,
                    "percentile_rank": None,
                    "population_size": 0,
                    "comparison_status": "INSUFFICIENT_BENCHMARK_DATA",
                }
            ]

        age_group = _compute_age_group(athlete.date_of_birth)
        sport = athlete.sport
        gender = athlete.gender

        comparisons: list[dict] = []

        # Compare metrics
        for metric in session.metrics:
            cmp = await self._compare_single(
                sport=sport,
                gender=gender,
                age_group=age_group,
                metric_name=metric.metric_name,
                athlete_value=metric.metric_value,
                unit=metric.unit,
            )
            comparisons.append(cmp)

        # Compare scores
        for score in session.scores:
            cmp = await self._compare_single(
                sport=sport,
                gender=gender,
                age_group=age_group,
                metric_name=score.score_name,
                athlete_value=score.score_value,
                unit="score",
            )
            comparisons.append(cmp)

        return comparisons

    async def _compare_single(
        self,
        sport: str,
        gender: str,
        age_group: str,
        metric_name: str,
        athlete_value: float,
        unit: str,
    ) -> dict:
        """
        Compare a single metric value against benchmarks.

        Steps:
        1. Exact match on sport, gender, age_group, metric_name
        2. If no row → INSUFFICIENT_BENCHMARK_DATA
        3. If population_size < 10 → DATA_NOT_AVAILABLE (percentile_rank=None)
        4. Compute percentile_rank: count(benchmark_value < athlete_value) / total * 100
        5. Determine comparison_status (ABOVE_MEDIAN / BELOW_MEDIAN / AT_MEDIAN)
        """
        # Query matching benchmarks
        result = await self.db.execute(
            select(Benchmark).where(
                Benchmark.sport == sport,
                Benchmark.gender == gender,
                Benchmark.age_group == age_group,
                Benchmark.metric_name == metric_name,
            )
        )
        benchmarks = result.scalars().all()

        # No match at all
        if not benchmarks:
            return {
                "metric_name": metric_name,
                "athlete_value": athlete_value,
                "unit": unit,
                "benchmark_median": None,
                "benchmark_p25": None,
                "benchmark_p75": None,
                "percentile_rank": None,
                "population_size": 0,
                "comparison_status": "INSUFFICIENT_BENCHMARK_DATA",
            }

        # Use the first matching row for reference percentiles
        ref = benchmarks[0]
        population_size = ref.population_size if ref.population_size else len(benchmarks)

        # Insufficient population
        if population_size < 10:
            return {
                "metric_name": metric_name,
                "athlete_value": athlete_value,
                "unit": unit,
                "benchmark_median": ref.percentile_50,
                "benchmark_p25": ref.percentile_25,
                "benchmark_p75": ref.percentile_75,
                "percentile_rank": None,
                "population_size": population_size,
                "comparison_status": "DATA_NOT_AVAILABLE",
            }

        # Compute percentile rank:
        # Count benchmarks with value strictly less than athlete_value,
        # then divide by total and multiply by 100.
        below_count = sum(
            1 for b in benchmarks if b.benchmark_value < athlete_value
        )
        total = len(benchmarks)
        percentile_rank = (below_count / total) * 100.0 if total > 0 else None

        # Determine comparison status relative to median
        median = ref.percentile_50
        if median is not None:
            if athlete_value > median:
                comparison_status = "ABOVE_MEDIAN"
            elif athlete_value < median:
                comparison_status = "BELOW_MEDIAN"
            else:
                comparison_status = "AT_MEDIAN"
        else:
            comparison_status = "DATA_NOT_AVAILABLE"

        return {
            "metric_name": metric_name,
            "athlete_value": athlete_value,
            "unit": unit,
            "benchmark_median": median,
            "benchmark_p25": ref.percentile_25,
            "benchmark_p75": ref.percentile_75,
            "percentile_rank": round(percentile_rank, 2) if percentile_rank is not None else None,
            "population_size": population_size,
            "comparison_status": comparison_status,
        }
