"""
BaseReportTemplate — config-driven ReportLab story builder.

Each assessment type gets the same overall layout (header, athlete info,
headline scores, grouped metric tables, benchmark comparison, narrative,
footer) but with assessment-specific titles, accent colors, and metric
groupings supplied via ``TemplateConfig``.
"""
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.services.report_styles import build_styles, get_palette
from app.services.report_templates.config import (
    METRIC_DISPLAY_NAMES,
    SCORE_DISPLAY_NAMES,
    TemplateConfig,
)

PAGE_WIDTH = 170 * mm  # A4 minus 20mm left/right margins


class BaseReportTemplate:
    """Config-driven renderer that builds a ReportLab story (list of flowables)."""

    def __init__(self, config: TemplateConfig):
        self.config = config
        palette = get_palette(config.assessment_type)
        self.accent = palette["accent"]
        self.accent_light = palette["accent_light"]
        self.styles = build_styles(self.accent)

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------

    def render(self, report_data: dict, narrative: str) -> list:
        elements: list = []
        elements += self._build_header(report_data)
        elements += self._build_athlete_info(report_data)
        elements += self._build_headline_scores(report_data)
        elements += self._build_metric_groups(report_data)
        elements += self._build_scores_table(report_data)
        elements += self._build_benchmark_table(report_data)
        elements += self._build_narrative(narrative)
        elements += self._build_footer()
        return elements

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------

    def _build_header(self, report_data: dict) -> list:
        styles = self.styles
        elements: list = [
            Paragraph(self.config.display_title, styles["title"]),
            Paragraph(self.config.subtitle, styles["subtitle"]),
            HRFlowable(
                width="100%",
                thickness=2,
                color=colors.HexColor(self.accent),
                spaceAfter=4 * mm,
            ),
        ]
        return elements

    # ------------------------------------------------------------------
    # Athlete info
    # ------------------------------------------------------------------

    def _build_athlete_info(self, report_data: dict) -> list:
        styles = self.styles
        cell, header_cell = styles["cell"], styles["cell_header"]

        rows = [
            [Paragraph("Name", header_cell), Paragraph(report_data["athlete_name"], cell),
             Paragraph("Sport", header_cell), Paragraph(report_data["sport"] or "—", cell)],
            [Paragraph("Gender", header_cell), Paragraph(report_data["gender"] or "—", cell),
             Paragraph("Date of Birth", header_cell), Paragraph(report_data["date_of_birth"], cell)],
            [Paragraph("Session Date", header_cell), Paragraph(report_data["assessment_date"], cell),
             Paragraph("Operator", header_cell), Paragraph(report_data["operator_id"], cell)],
        ]

        table = Table(rows, colWidths=[30 * mm, 55 * mm, 30 * mm, 55 * mm])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor(self.accent)),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor(self.accent)),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))

        return [
            Paragraph("Athlete Information", styles["section_header"]),
            table,
            Spacer(1, 2 * mm),
        ]

    # ------------------------------------------------------------------
    # Headline score cards
    # ------------------------------------------------------------------

    def _build_headline_scores(self, report_data: dict) -> list:
        if not self.config.headline_score_ids:
            return []

        scores_by_id = {s["score_name"]: s for s in report_data.get("scores", [])}
        cards = []
        for score_id in self.config.headline_score_ids:
            score = scores_by_id.get(score_id)
            if score is None:
                continue
            label = SCORE_DISPLAY_NAMES.get(score_id, score["score_name"])
            if score["value"] is not None:
                value_para = Paragraph(f"{score['value']:.1f}", self.styles["score_value"])
            else:
                value_para = Paragraph(score["status"] or "N/A", self.styles["score_status"])
            cards.append([value_para, Paragraph(label, self.styles["score_label"])])

        if not cards:
            return []

        col_width = PAGE_WIDTH / len(cards)
        cell_table = Table(
            [[Table([[c[0]], [c[1]]], colWidths=[col_width - 4 * mm]) for c in cards]],
            colWidths=[col_width] * len(cards),
        )
        cell_table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor(self.accent)),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor(self.accent)),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(self.accent_light)),
            ("TOPPADDING", (0, 0), (-1, -1), 4 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4 * mm),
        ]))

        return [
            Paragraph("Headline Scores", self.styles["section_header"]),
            cell_table,
            Spacer(1, 2 * mm),
        ]

    # ------------------------------------------------------------------
    # Grouped metric tables
    # ------------------------------------------------------------------

    def _build_metric_groups(self, report_data: dict) -> list:
        metrics = report_data.get("metrics", [])
        if not metrics:
            return [
                Paragraph("Metrics", self.styles["section_header"]),
                Paragraph("<i>No metrics recorded.</i>", self.styles["info"]),
                Spacer(1, 2 * mm),
            ]

        metrics_by_id = {m["metric_name"]: m for m in metrics}
        elements: list = []

        grouped_ids: set[str] = set()
        for group_label, metric_ids in self.config.metric_groups:
            rows = [m for mid, m in ((mid, metrics_by_id.get(mid)) for mid in metric_ids) if m is not None]
            grouped_ids.update(metric_ids)
            if not rows:
                continue
            elements.append(Paragraph(group_label, self.styles["section_header"]))
            elements.append(self._metric_table(rows))
            elements.append(Spacer(1, 2 * mm))

        # Anything not covered by an explicit group goes in "Additional Metrics"
        leftover = [m for m in metrics if m["metric_name"] not in grouped_ids]
        if leftover:
            elements.append(Paragraph("Additional Metrics", self.styles["section_header"]))
            elements.append(self._metric_table(leftover))
            elements.append(Spacer(1, 2 * mm))

        return elements

    def _metric_table(self, rows: list[dict]) -> Table:
        header_cell = self.styles["cell_header"]
        cell = self.styles["cell"]

        data = [[
            Paragraph("Metric", header_cell),
            Paragraph("Value", header_cell),
            Paragraph("Unit", header_cell),
            Paragraph("Status", header_cell),
        ]]
        for m in rows:
            label = METRIC_DISPLAY_NAMES.get(m["metric_name"], m["metric_name"])
            value_text = f"{m['value']:.2f}" if m["value"] is not None else "N/A"
            data.append([
                Paragraph(label, cell),
                Paragraph(value_text, cell),
                Paragraph(m["unit"], cell),
                Paragraph(m["status"], cell),
            ])

        return self._make_table(data, col_widths=[70 * mm, 35 * mm, 30 * mm, 35 * mm], header_row=True)

    # ------------------------------------------------------------------
    # Scores table (non-headline)
    # ------------------------------------------------------------------

    def _build_scores_table(self, report_data: dict) -> list:
        scores = report_data.get("scores", [])
        remaining = [s for s in scores if s["score_name"] not in self.config.headline_score_ids]
        if not remaining:
            return []

        header_cell = self.styles["cell_header"]
        cell = self.styles["cell"]
        data = [[
            Paragraph("Score", header_cell),
            Paragraph("Value (0-100)", header_cell),
            Paragraph("Status", header_cell),
        ]]
        for s in remaining:
            label = SCORE_DISPLAY_NAMES.get(s["score_name"], s["score_name"])
            value_text = f"{s['value']:.1f}" if s["value"] is not None else "N/A"
            data.append([
                Paragraph(label, cell),
                Paragraph(value_text, cell),
                Paragraph(s["status"], cell),
            ])

        return [
            Paragraph("Additional Scores", self.styles["section_header"]),
            self._make_table(data, col_widths=[70 * mm, 50 * mm, 50 * mm], header_row=True),
            Spacer(1, 2 * mm),
        ]

    # ------------------------------------------------------------------
    # Benchmark comparison
    # ------------------------------------------------------------------

    def _build_benchmark_table(self, report_data: dict) -> list:
        comparisons = report_data.get("benchmark_comparisons", [])
        elements = [Paragraph("Benchmark Comparison", self.styles["section_header"])]

        if not comparisons:
            elements.append(Paragraph("<i>No benchmark data available for comparison.</i>", self.styles["info"]))
            elements.append(Spacer(1, 2 * mm))
            return elements

        header_cell = self.styles["cell_header"]
        cell = self.styles["cell"]
        data = [[
            Paragraph("Metric", header_cell),
            Paragraph("Athlete Value", header_cell),
            Paragraph("Benchmark Median", header_cell),
            Paragraph("Percentile", header_cell),
            Paragraph("Status", header_cell),
        ]]
        for c in comparisons:
            label = METRIC_DISPLAY_NAMES.get(c["metric_name"], SCORE_DISPLAY_NAMES.get(c["metric_name"], c["metric_name"]))
            pr = f"{c['percentile_rank']:.0f}" if c.get("percentile_rank") is not None else "N/A"
            median = f"{c['benchmark_median']:.1f}" if c.get("benchmark_median") is not None else "N/A"
            status = c.get("comparison_status", "N/A")
            athlete_value = c["athlete_value"]
            value_text = f"{athlete_value:.1f} {c['unit']}" if athlete_value is not None else "N/A"
            data.append([
                Paragraph(label, cell),
                Paragraph(value_text, cell),
                Paragraph(median, cell),
                Paragraph(pr, cell),
                Paragraph(status, cell),
            ])

        elements.append(self._make_table(
            data,
            col_widths=[45 * mm, 35 * mm, 35 * mm, 25 * mm, 30 * mm],
            header_row=True,
        ))
        elements.append(Spacer(1, 2 * mm))
        return elements

    # ------------------------------------------------------------------
    # Narrative + footer
    # ------------------------------------------------------------------

    def _build_narrative(self, narrative: str) -> list:
        return [
            Paragraph("Assessment Narrative", self.styles["section_header"]),
            Paragraph(narrative, self.styles["narrative"]),
        ]

    def _build_footer(self) -> list:
        return [
            Spacer(1, 8 * mm),
            HRFlowable(width="100%", thickness=0.5, color=colors.grey, spaceAfter=2 * mm),
            Paragraph(
                "Generated by SIE v0.1.0 | DATA_NOT_AVAILABLE indicates a value could not be computed",
                self.styles["footer"],
            ),
        ]

    # ------------------------------------------------------------------
    # Shared table styling
    # ------------------------------------------------------------------

    def _make_table(self, data: list, col_widths: list | None, header_row: bool = False) -> Table:
        table = Table(data, colWidths=col_widths, repeatRows=1 if header_row else 0)

        style_cmds = [
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]

        if header_row:
            style_cmds.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(self.accent)))

        for i in range(1, len(data)):
            if i % 2 == 0:
                style_cmds.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor(self.accent_light)))

        table.setStyle(TableStyle(style_cmds))
        return table
