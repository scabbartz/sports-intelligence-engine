"""
Report Service — generates PDF reports with benchmark comparisons
and template-based narratives, uploads to MinIO, and persists metadata.
"""
import io
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.assessment_session import AssessmentSession
from app.models.athlete import Athlete
from app.models.metrics import Report
from app.analytics.benchmark_engine import BenchmarkService
from app.services.minio_client import upload_bytes


class ReportService:
    """
    Generates PDF assessment reports with:
      - Athlete demographics
      - Raw metrics table
      - Scores table
      - Benchmark comparisons
      - Template-based narrative
    PDF is uploaded to MinIO and a Report row is created in the DB.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def generate_report(self, session_id: UUID) -> str:
        """
        Full report generation pipeline.

        Returns the MinIO object key (reports/{session_id}/report.pdf).
        """
        # 1. Load session with all related data
        stmt = (
            select(AssessmentSession)
            .where(AssessmentSession.session_id == session_id)
            .options(
                selectinload(AssessmentSession.athlete),
                selectinload(AssessmentSession.metrics),
                selectinload(AssessmentSession.scores),
            )
        )
        result = await self.db.execute(stmt)
        session = result.scalar_one_or_none()

        if session is None:
            raise ValueError(f"Session {session_id} not found")

        athlete = session.athlete
        if athlete is None:
            raise ValueError(f"Athlete not found for session {session_id}")

        # 2. Run benchmark comparison
        benchmark_svc = BenchmarkService(self.db)
        benchmark_comparisons = await benchmark_svc.compare(session)

        # 3. Assemble report data
        report_data = self._assemble_report_data(
            session=session,
            athlete=athlete,
            benchmark_comparisons=benchmark_comparisons,
        )

        # 4. Generate narrative
        narrative = self._generate_narrative(report_data)

        # 5. Generate PDF
        pdf_bytes = self._generate_pdf(report_data, narrative)

        # 6. Upload to MinIO
        object_key = f"reports/{session_id}/report.pdf"
        await upload_bytes(object_key, pdf_bytes, content_type="application/pdf")

        # 7. Create Report row in DB
        report = Report(
            session_id=session_id,
            pdf_path=object_key,
            narrative_text=narrative,
            generated_at=datetime.now(timezone.utc),
        )
        self.db.add(report)
        await self.db.commit()

        return object_key

    # ------------------------------------------------------------------
    # Data assembly
    # ------------------------------------------------------------------

    def _assemble_report_data(
        self,
        session: AssessmentSession,
        athlete: Athlete,
        benchmark_comparisons: list[dict],
    ) -> dict:
        """Build a structured dict of all values needed for the PDF."""
        metrics_raw = [
            {
                "metric_name": m.metric_name,
                "value": m.metric_value,
                "unit": m.unit,
                "status": m.status or "OK",
            }
            for m in session.metrics
        ]

        scores_raw = [
            {
                "score_name": s.score_name,
                "value": s.score_value,
                "status": s.status or "OK",
            }
            for s in session.scores
        ]

        return {
            "athlete_name": f"{athlete.first_name} {athlete.last_name}",
            "sport": athlete.sport,
            "gender": athlete.gender,
            "date_of_birth": athlete.date_of_birth.isoformat() if athlete.date_of_birth else "N/A",
            "session_id": str(session.session_id),
            "assessment_type": session.assessment_type,
            "assessment_date": session.assessment_date.isoformat() if session.assessment_date else "N/A",
            "operator_id": session.operator_id or "N/A",
            "metrics": metrics_raw,
            "scores": scores_raw,
            "benchmark_comparisons": benchmark_comparisons,
        }

    # ------------------------------------------------------------------
    # Narrative generation (template-based)
    # ------------------------------------------------------------------

    def _generate_narrative(self, report_data: dict) -> str:
        """
        Build a 4-6 sentence plain-English narrative for coaches.

        No LLM call — pure template assembly.
        """
        name = report_data["athlete_name"]
        assessment = report_data["assessment_type"]
        adate = report_data["assessment_date"]
        sport = report_data["sport"]
        gender = report_data["gender"]
        comparisons = report_data.get("benchmark_comparisons", [])
        metrics = report_data.get("metrics", [])
        scores = report_data.get("scores", [])

        from app.services.report_templates import display_name

        sentences: list[str] = []

        # Opening
        sentences.append(
            f"Athlete {name} completed the {display_name(assessment)} assessment on {adate}."
        )

        # Scores summary
        if scores:
            score_parts = []
            for s in scores:
                label = display_name(s["score_name"])
                if s["value"] is None:
                    score_parts.append(f"{label}: {s['status']}")
                else:
                    score_parts.append(f"{label}: {s['value']:.1f}/100")
            sentences.append("Scores: " + "; ".join(score_parts) + ".")

        # Benchmark comparisons
        benchmark_parts = []
        missing_data_metrics = []
        for c in comparisons:
            label = display_name(c["metric_name"])
            if c["comparison_status"] == "INSUFFICIENT_BENCHMARK_DATA":
                missing_data_metrics.append(label)
                continue
            if c["comparison_status"] == "DATA_NOT_AVAILABLE":
                missing_data_metrics.append(label)
                continue

            status_text = {
                "ABOVE_MEDIAN": "above",
                "BELOW_MEDIAN": "below",
                "AT_MEDIAN": "at",
            }.get(c["comparison_status"], c["comparison_status"].lower())

            pr = c.get("percentile_rank")
            pr_text = f" ({pr:.0f}th percentile)" if pr is not None else ""
            benchmark_parts.append(
                f"{label}: {c['athlete_value']} {c['unit']} — {status_text} median{pr_text}"
            )

        if benchmark_parts:
            sentences.append(
                f"Compared to {sport} {gender} athletes: " + "; ".join(benchmark_parts) + "."
            )

        # Asymmetry check (>10% difference between left/right metrics)
        asymmetry_notes = self._detect_asymmetry(metrics)
        if asymmetry_notes:
            sentences.append(f"Asymmetry noted: {asymmetry_notes}")

        # Missing data
        if missing_data_metrics:
            sentences.append(
                f"Benchmark data not available for: {', '.join(missing_data_metrics)}."
            )

        # Closing
        sentences.append(
            "Generated by SIE v0.1.0. Values marked DATA_NOT_AVAILABLE could not be "
            "compared against current population benchmarks."
        )

        return " ".join(sentences)

    @staticmethod
    def _detect_asymmetry(metrics: list[dict]) -> str | None:
        """Check for left/right asymmetry > 10% in paired metrics."""
        left_values: dict[str, float] = {}
        right_values: dict[str, float] = {}
        for m in metrics:
            if m["value"] is None:
                continue
            name = m["metric_name"].lower()
            if "_left" in name:
                base = name.replace("_left", "")
                left_values[base] = m["value"]
            elif "_right" in name:
                base = name.replace("_right", "")
                right_values[base] = m["value"]

        asym_parts = []
        for base in set(left_values.keys()) & set(right_values.keys()):
            lv = left_values[base]
            rv = right_values[base]
            if lv == 0 and rv == 0:
                continue
            diff_pct = abs(lv - rv) / max(abs(lv), abs(rv), 1e-6) * 100
            if diff_pct > 10:
                asym_parts.append(
                    f"{base}: Left={lv:.1f}, Right={rv:.1f} ({diff_pct:.0f}% difference)"
                )

        return "; ".join(asym_parts) if asym_parts else None

    # ------------------------------------------------------------------
    # PDF generation (ReportLab)
    # ------------------------------------------------------------------

    def _generate_pdf(self, report_data: dict, narrative: str) -> bytes:
        """
        Generate a multi-page PDF using ReportLab.

        Dispatches to the assessment-specific ``BaseReportTemplate`` configured
        in ``report_templates/config.py`` (Poppins fonts, accent palette,
        grouped metric tables, headline score cards), falling back to the
        generic template for unrecognised assessment types.
        """
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate

        from app.services.report_templates import BaseReportTemplate
        from app.services.report_templates.config import get_template

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=20 * mm,
            rightMargin=20 * mm,
            topMargin=15 * mm,
            bottomMargin=20 * mm,
            title=f"SIE Assessment Report — {report_data['athlete_name']}",
            author="SIE Backend",
        )

        config = get_template(report_data["assessment_type"])
        template = BaseReportTemplate(config)
        elements = template.render(report_data, narrative)

        doc.build(elements)
        return buf.getvalue()
