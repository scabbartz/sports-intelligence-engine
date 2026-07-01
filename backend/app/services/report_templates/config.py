"""
Per-assessment-type report layout configuration.

``ASSESSMENT_TEMPLATES`` maps an ``assessment_type`` (from
``alembic/seeds/seed_registry_data.py``) to a ``TemplateConfig`` describing how
``BaseReportTemplate`` should group metrics, which scores to feature as
headline cards, and what title/subtitle to show.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class TemplateConfig:
    assessment_type: str
    display_title: str
    subtitle: str
    metric_groups: list[tuple[str, list[str]]] = field(default_factory=list)
    headline_score_ids: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Human-readable labels for metric_ids / score_ids
# (these IDs are stored verbatim in Metric.metric_name / Score.score_name)
# ---------------------------------------------------------------------------
METRIC_DISPLAY_NAMES: dict[str, str] = {
    "knee_angle_left": "Knee Angle (Left)",
    "knee_angle_right": "Knee Angle (Right)",
    "hip_angle_left": "Hip Angle (Left)",
    "hip_angle_right": "Hip Angle (Right)",
    "trunk_angle": "Trunk Angle",
    "squat_depth": "Squat Depth",
    "knee_alignment": "Knee Alignment",
    "hip_stability": "Hip Stability",
    "flight_time": "Flight Time",
    "jump_height": "Jump Height",
    "stride_length": "Stride Length",
    "cadence": "Cadence",
    "body_sway_lateral": "Body Sway (Lateral)",
    "cog_stability": "COG Stability",
    "torso_rotation": "Torso Rotation",
    "shoulder_mobility": "Shoulder Mobility",
    "stroke_symmetry": "Stroke Symmetry",
    "height": "Standing Height",
    "peak_velocity": "Peak Velocity",
}

SCORE_DISPLAY_NAMES: dict[str, str] = {
    "mobility_score_squat": "Mobility Score",
    "stability_score_squat": "Stability Score",
    "stability_score_sls": "Stability Score",
    "symmetry_score_sls": "Symmetry Score",
    "power_score": "Power Score",
    "sprint_score": "Sprint Score",
    "balance_score": "Balance Score",
    "technique_score": "Technique Score",
}

ASSESSMENT_DISPLAY_NAMES: dict[str, str] = {
    "squat_assessment": "Squat Assessment",
    "single_leg_squat": "Single Leg Squat",
    "vertical_jump": "Vertical Jump",
    "sprint_analysis": "Sprint Analysis",
    "balance_assessment": "Balance Assessment",
    "canoe_v1": "Canoe/Kayak Assessment",
}


def display_name(identifier: str) -> str:
    """Resolve a metric_id/score_id/assessment_type to its human-readable label."""
    return (
        METRIC_DISPLAY_NAMES.get(identifier)
        or SCORE_DISPLAY_NAMES.get(identifier)
        or ASSESSMENT_DISPLAY_NAMES.get(identifier)
        or identifier
    )


# ---------------------------------------------------------------------------
# Per-assessment layouts
# ---------------------------------------------------------------------------
ASSESSMENT_TEMPLATES: dict[str, TemplateConfig] = {
    "squat_assessment": TemplateConfig(
        assessment_type="squat_assessment",
        display_title="Squat Assessment Report",
        subtitle="Bilateral squat biomechanics — mobility & stability",
        metric_groups=[
            ("Lower Body Mechanics", [
                "knee_angle_left", "knee_angle_right",
                "hip_angle_left", "hip_angle_right",
            ]),
            ("Posture & Depth", ["trunk_angle", "squat_depth"]),
            ("Body Metrics", ["height"]),
        ],
        headline_score_ids=["mobility_score_squat", "stability_score_squat"],
    ),
    "single_leg_squat": TemplateConfig(
        assessment_type="single_leg_squat",
        display_title="Single Leg Squat Report",
        subtitle="Knee alignment, hip stability & symmetry",
        metric_groups=[
            ("Lower Body Mechanics", ["knee_alignment", "hip_stability"]),
        ],
        headline_score_ids=["stability_score_sls", "symmetry_score_sls"],
    ),
    "vertical_jump": TemplateConfig(
        assessment_type="vertical_jump",
        display_title="Vertical Jump Report",
        subtitle="Countermovement jump — flight time & power",
        metric_groups=[
            ("Jump Performance", ["flight_time", "jump_height"]),
        ],
        headline_score_ids=["power_score"],
    ),
    "sprint_analysis": TemplateConfig(
        assessment_type="sprint_analysis",
        display_title="Sprint Analysis Report",
        subtitle="Running gait — stride, cadence & velocity",
        metric_groups=[
            ("Gait Metrics", ["stride_length", "cadence", "peak_velocity"]),
        ],
        headline_score_ids=["sprint_score"],
    ),
    "balance_assessment": TemplateConfig(
        assessment_type="balance_assessment",
        display_title="Balance Assessment Report",
        subtitle="Static balance — sway & centre-of-gravity stability",
        metric_groups=[
            ("Balance Metrics", ["body_sway_lateral", "cog_stability"]),
        ],
        headline_score_ids=["balance_score"],
    ),
    "canoe_v1": TemplateConfig(
        assessment_type="canoe_v1",
        display_title="Canoe / Kayak Assessment Report",
        subtitle="Paddle technique — rotation, mobility & symmetry",
        metric_groups=[
            ("Paddle Technique", ["torso_rotation", "shoulder_mobility", "stroke_symmetry"]),
        ],
        headline_score_ids=["technique_score"],
    ),
}

GENERIC_TEMPLATE = TemplateConfig(
    assessment_type="default",
    display_title="Athlete Assessment Report",
    subtitle="Sports Intelligence Engine assessment results",
    metric_groups=[],
    headline_score_ids=[],
)


def get_template(assessment_type: str) -> TemplateConfig:
    return ASSESSMENT_TEMPLATES.get(assessment_type, GENERIC_TEMPLATE)
