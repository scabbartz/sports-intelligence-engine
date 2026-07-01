"""
Seed data for assessment_library, metric_registry, and score_registry tables.

All 6 assessments, 19 metrics, and 8 score formulas from the blueprint.
"""

from sqlalchemy import select
from app.models.registry import AssessmentLibrary, MetricRegistry, ScoreRegistry

# ---------------------------------------------------------------------------
# Assessment Library — 6 assessments
# ---------------------------------------------------------------------------
ASSESSMENT_LIBRARY_SEED: list[dict] = [
    {
        "assessment_id": "squat_assessment",
        "assessment_name": "Squat Assessment",
        "description": "Bilateral squat biomechanical assessment measuring knee angles, hip angles, trunk angle, and squat depth",
        "minimum_cameras": 3,
        "is_active": True,
    },
    {
        "assessment_id": "single_leg_squat",
        "assessment_name": "Single Leg Squat",
        "description": "Single-leg squat assessing knee alignment, hip stability, and balance",
        "minimum_cameras": 3,
        "is_active": True,
    },
    {
        "assessment_id": "vertical_jump",
        "assessment_name": "Vertical Jump",
        "description": "Countermovement jump measuring flight time and derived jump height",
        "minimum_cameras": 3,
        "is_active": True,
    },
    {
        "assessment_id": "sprint_analysis",
        "assessment_name": "Sprint Analysis",
        "description": "Running gait analysis measuring stride length, cadence, and peak velocity",
        "minimum_cameras": 2,
        "is_active": True,
    },
    {
        "assessment_id": "balance_assessment",
        "assessment_name": "Balance Assessment",
        "description": "Static balance hold measuring body sway and COG stability",
        "minimum_cameras": 3,
        "is_active": True,
    },
    {
        "assessment_id": "canoe_v1",
        "assessment_name": "Canoe/Kayak Assessment V1",
        "description": "Paddle technique assessment measuring torso rotation, shoulder mobility, and stroke symmetry",
        "minimum_cameras": 3,
        "is_active": True,
    },
]

# ---------------------------------------------------------------------------
# Metric Registry — 19 metrics
# ---------------------------------------------------------------------------
METRIC_REGISTRY_SEED: list[dict] = [
    # ---- Squat Assessment (6) ----
    {
        "metric_id": "knee_angle_left",
        "metric_name": "Knee Angle (Left)",
        "description": "Angle between hip-knee and knee-ankle vectors (left side)",
        "unit": "degrees",
        "formula": "arccos(dot(v1,v2)/(|v1||v2|)) * 180/pi where v1=knee->hip, v2=knee->ankle",
        "source": "mediapipe_3d",
        "assessment_type": "squat_assessment",
        "valid_range_min": 0,
        "valid_range_max": 180,
        "calculator_class": "app.metrics.calculators.joint_angle.KneeAngleCalculator",
    },
    {
        "metric_id": "knee_angle_right",
        "metric_name": "Knee Angle (Right)",
        "description": "Angle between hip-knee and knee-ankle vectors (right side)",
        "unit": "degrees",
        "formula": "arccos(dot(v1,v2)/(|v1||v2|)) * 180/pi where v1=knee->hip, v2=knee->ankle",
        "source": "mediapipe_3d",
        "assessment_type": "squat_assessment",
        "valid_range_min": 0,
        "valid_range_max": 180,
        "calculator_class": "app.metrics.calculators.joint_angle.KneeAngleCalculator",
    },
    {
        "metric_id": "hip_angle_left",
        "metric_name": "Hip Angle (Left)",
        "description": "Angle between shoulder-hip and hip-knee vectors (left side)",
        "unit": "degrees",
        "formula": "arccos(dot(v1,v2)/(|v1||v2|)) * 180/pi where v1=shoulder->hip, v2=hip->knee",
        "source": "mediapipe_3d",
        "assessment_type": "squat_assessment",
        "valid_range_min": 0,
        "valid_range_max": 180,
        "calculator_class": "app.metrics.calculators.joint_angle.HipAngleCalculator",
    },
    {
        "metric_id": "hip_angle_right",
        "metric_name": "Hip Angle (Right)",
        "description": "Angle between shoulder-hip and hip-knee vectors (right side)",
        "unit": "degrees",
        "formula": "arccos(dot(v1,v2)/(|v1||v2|)) * 180/pi",
        "source": "mediapipe_3d",
        "assessment_type": "squat_assessment",
        "valid_range_min": 0,
        "valid_range_max": 180,
        "calculator_class": "app.metrics.calculators.joint_angle.HipAngleCalculator",
    },
    {
        "metric_id": "trunk_angle",
        "metric_name": "Trunk Angle",
        "description": "Angle of spine from vertical axis",
        "unit": "degrees",
        "formula": "arccos(dot(spine_vec, vertical_vec) / (|spine_vec| * |vertical_vec|)) * 180/pi",
        "source": "mediapipe_3d",
        "assessment_type": "squat_assessment",
        "valid_range_min": 0,
        "valid_range_max": 90,
        "calculator_class": "app.metrics.calculators.joint_angle.TrunkAngleCalculator",
    },
    {
        "metric_id": "squat_depth",
        "metric_name": "Squat Depth",
        "description": "Hip height as fraction of standing height",
        "unit": "ratio",
        "formula": "hip_height / standing_height",
        "source": "mediapipe_3d",
        "assessment_type": "squat_assessment",
        "valid_range_min": 0,
        "valid_range_max": 1.5,
        "calculator_class": "app.metrics.calculators.squat_depth.SquatDepthCalculator",
    },
    # ---- Single Leg Squat (2) ----
    {
        "metric_id": "knee_alignment",
        "metric_name": "Knee Alignment",
        "description": "Medial/lateral knee deviation in mm from hip-ankle line",
        "unit": "mm",
        "formula": "perpendicular distance from knee to hip-ankle line in frontal plane",
        "source": "mediapipe_3d",
        "assessment_type": "single_leg_squat",
        "valid_range_min": -150,
        "valid_range_max": 150,
        "calculator_class": "app.metrics.calculators.alignment.KneeAlignmentCalculator",
    },
    {
        "metric_id": "hip_stability",
        "metric_name": "Hip Stability",
        "description": "Pelvic drop angle during single-leg loading",
        "unit": "degrees",
        "formula": "angle between hip line and horizontal in frontal plane",
        "source": "mediapipe_3d",
        "assessment_type": "single_leg_squat",
        "valid_range_min": 0,
        "valid_range_max": 45,
        "calculator_class": "app.metrics.calculators.stability.HipStabilityCalculator",
    },
    # ---- Vertical Jump (2) ----
    {
        "metric_id": "flight_time",
        "metric_name": "Flight Time",
        "description": "Time between takeoff and landing frames",
        "unit": "s",
        "formula": "(landing_frame - takeoff_frame) / fps",
        "source": "mediapipe_3d",
        "assessment_type": "vertical_jump",
        "valid_range_min": 0,
        "valid_range_max": 1.2,
        "calculator_class": "app.metrics.calculators.jump.JumpFlightTimeCalculator",
    },
    {
        "metric_id": "jump_height",
        "metric_name": "Jump Height",
        "description": "Vertical jump height from Newtonian flight time formula",
        "unit": "cm",
        "formula": "g * t^2 / 8 where t=flight_time, g=9.81",
        "source": "derived",
        "assessment_type": "vertical_jump",
        "valid_range_min": 0,
        "valid_range_max": 100,
        "calculator_class": "app.metrics.calculators.jump.JumpFlightTimeCalculator",
    },
    # ---- Sprint Analysis (2) ----
    {
        "metric_id": "stride_length",
        "metric_name": "Stride Length",
        "description": "Mean distance between successive same-foot heel strikes",
        "unit": "m",
        "formula": "mean Euclidean distance between successive heel strikes in XY plane",
        "source": "mediapipe_3d",
        "assessment_type": "sprint_analysis",
        "valid_range_min": 0.5,
        "valid_range_max": 3.5,
        "calculator_class": "app.metrics.calculators.gait.StrideLengthCalculator",
    },
    {
        "metric_id": "cadence",
        "metric_name": "Cadence",
        "description": "Steps per second across sprint window",
        "unit": "steps/s",
        "formula": "total_steps / duration_seconds",
        "source": "mediapipe_3d",
        "assessment_type": "sprint_analysis",
        "valid_range_min": 1.0,
        "valid_range_max": 6.0,
        "calculator_class": "app.metrics.calculators.gait.CadenceCalculator",
    },
    # ---- Balance Assessment (2) ----
    {
        "metric_id": "body_sway_lateral",
        "metric_name": "Body Sway (Lateral)",
        "description": "Lateral RMS deviation of COG from mean position",
        "unit": "mm",
        "formula": "sqrt(mean((x - mean_x)^2))",
        "source": "freemocap_cog",
        "assessment_type": "balance_assessment",
        "valid_range_min": 0,
        "valid_range_max": 200,
        "calculator_class": "app.metrics.calculators.balance.BodySwayCalculator",
    },
    {
        "metric_id": "cog_stability",
        "metric_name": "COG Stability",
        "description": "Total COG path length in horizontal plane",
        "unit": "mm",
        "formula": "sum of Euclidean distances between successive COG XY positions",
        "source": "freemocap_cog",
        "assessment_type": "balance_assessment",
        "valid_range_min": 0,
        "valid_range_max": 200,
        "calculator_class": "app.metrics.calculators.balance.COGStabilityCalculator",
    },
    # ---- Canoe V1 (3) ----
    {
        "metric_id": "torso_rotation",
        "metric_name": "Torso Rotation",
        "description": "Peak rotation angle of shoulder line relative to hip line in horizontal plane",
        "unit": "degrees",
        "formula": "max(abs(atan2(cross, dot))) where cross/dot are shoulder-hip vectors in XY",
        "source": "mediapipe_3d",
        "assessment_type": "canoe_v1",
        "valid_range_min": 0,
        "valid_range_max": 90,
        "calculator_class": "app.metrics.calculators.canoe.TorsoRotationCalculator",
    },
    {
        "metric_id": "shoulder_mobility",
        "metric_name": "Shoulder Mobility",
        "description": "Peak upper arm elevation angle during paddle stroke",
        "unit": "degrees",
        "formula": "arccos(dot(upper_arm, torso) / (|upper_arm| * |torso|)) * 180/pi",
        "source": "mediapipe_3d",
        "assessment_type": "canoe_v1",
        "valid_range_min": 0,
        "valid_range_max": 180,
        "calculator_class": "app.metrics.calculators.canoe.ShoulderMobilityCalculator",
    },
    {
        "metric_id": "stroke_symmetry",
        "metric_name": "Stroke Symmetry",
        "description": "Ratio of left-stroke peak to right-stroke peak elbow elevation",
        "unit": "ratio",
        "formula": "min(left_peak, right_peak) / max(left_peak, right_peak)",
        "source": "mediapipe_3d",
        "assessment_type": "canoe_v1",
        "valid_range_min": 0,
        "valid_range_max": 1.0,
        "calculator_class": "app.metrics.calculators.canoe.StrokeSymmetryCalculator",
    },
    # ---- Shared (2) ----
    {
        "metric_id": "height",
        "metric_name": "Standing Height",
        "description": "Nose-to-ankle vertical distance at maximum upright frame",
        "unit": "mm",
        "formula": "max(nose_z - ankle_midpoint_z) across all frames",
        "source": "mediapipe_3d",
        "assessment_type": "squat_assessment",
        "valid_range_min": 1000,
        "valid_range_max": 2500,
        "calculator_class": "app.metrics.calculators.anthropometry.HeightCalculator",
    },
    {
        "metric_id": "peak_velocity",
        "metric_name": "Peak Velocity",
        "description": "Maximum COG speed during assessment",
        "unit": "m/s",
        "formula": "max(|diff(cog_position) / dt|) after Butterworth filter",
        "source": "freemocap_cog",
        "assessment_type": "sprint_analysis",
        "valid_range_min": 0,
        "valid_range_max": 15,
        "calculator_class": "app.metrics.calculators.velocity.CentreOfMassVelocityCalculator",
    },
]

# ---------------------------------------------------------------------------
# Score Registry — 8 score formulas
# ---------------------------------------------------------------------------
SCORE_REGISTRY_SEED: list[dict] = [
    {
        "score_id": "mobility_score_squat",
        "score_name": "Mobility Score",
        "assessment_type": "squat_assessment",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "weighted_average",
        "formula_config": {
            "components": [
                {"metric_id": "knee_angle_left", "weight": 0.2, "input_min": 60, "input_max": 120},
                {"metric_id": "knee_angle_right", "weight": 0.2, "input_min": 60, "input_max": 120},
                {"metric_id": "hip_angle_left", "weight": 0.15, "input_min": 50, "input_max": 130},
                {"metric_id": "hip_angle_right", "weight": 0.15, "input_min": 50, "input_max": 130},
                {"metric_id": "squat_depth", "weight": 0.3, "input_min": 0.5, "input_max": 1.2},
            ],
        },
        "scorer_class": "app.analytics.scoring.WeightedAverageScorer",
    },
    {
        "score_id": "stability_score_squat",
        "score_name": "Stability Score",
        "assessment_type": "squat_assessment",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "weighted_average",
        "formula_config": {
            "components": [
                {"metric_id": "trunk_angle", "weight": 0.5, "input_min": 0, "input_max": 45},
                {"metric_id": "knee_alignment", "weight": 0.5, "input_min": -50, "input_max": 50},
            ],
        },
        "scorer_class": "app.analytics.scoring.WeightedAverageScorer",
    },
    {
        "score_id": "stability_score_sls",
        "score_name": "Stability Score",
        "assessment_type": "single_leg_squat",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "weighted_average",
        "formula_config": {
            "components": [
                {"metric_id": "knee_alignment", "weight": 0.4, "input_min": -50, "input_max": 50},
                {"metric_id": "hip_stability", "weight": 0.6, "input_min": 0, "input_max": 30},
            ],
        },
        "scorer_class": "app.analytics.scoring.WeightedAverageScorer",
    },
    {
        "score_id": "symmetry_score_sls",
        "score_name": "Symmetry Score",
        "assessment_type": "single_leg_squat",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "linear_map",
        "formula_config": {
            "metric_id": "knee_alignment",
            "input_min": -100,
            "input_max": 100,
            "output_min": 0,
            "output_max": 100,
            "invert": True,
        },
        "scorer_class": "app.analytics.scoring.LinearMapScorer",
    },
    {
        "score_id": "power_score",
        "score_name": "Power Score",
        "assessment_type": "vertical_jump",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "linear_map",
        "formula_config": {
            "metric_id": "jump_height",
            "input_min": 0,
            "input_max": 60,
            "output_min": 0,
            "output_max": 100,
        },
        "scorer_class": "app.analytics.scoring.LinearMapScorer",
    },
    {
        "score_id": "sprint_score",
        "score_name": "Sprint Score",
        "assessment_type": "sprint_analysis",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "weighted_average",
        "formula_config": {
            "components": [
                {"metric_id": "stride_length", "weight": 0.35, "input_min": 1.0, "input_max": 3.0},
                {"metric_id": "cadence", "weight": 0.35, "input_min": 2.0, "input_max": 5.0},
                {"metric_id": "peak_velocity", "weight": 0.3, "input_min": 2.0, "input_max": 10.0},
            ],
        },
        "scorer_class": "app.analytics.scoring.WeightedAverageScorer",
    },
    {
        "score_id": "balance_score",
        "score_name": "Balance Score",
        "assessment_type": "balance_assessment",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "weighted_average",
        "formula_config": {
            "components": [
                {"metric_id": "body_sway_lateral", "weight": 0.5, "input_min": 0, "input_max": 100, "invert": True},
                {"metric_id": "cog_stability", "weight": 0.5, "input_min": 0, "input_max": 150, "invert": True},
            ],
        },
        "scorer_class": "app.analytics.scoring.WeightedAverageScorer",
    },
    {
        "score_id": "technique_score",
        "score_name": "Technique Score",
        "assessment_type": "canoe_v1",
        "output_range_min": 0,
        "output_range_max": 100,
        "formula_type": "weighted_average",
        "formula_config": {
            "components": [
                {"metric_id": "torso_rotation", "weight": 0.3, "input_min": 20, "input_max": 70},
                {"metric_id": "shoulder_mobility", "weight": 0.3, "input_min": 60, "input_max": 160},
                {"metric_id": "stroke_symmetry", "weight": 0.4, "input_min": 0.5, "input_max": 1.0},
            ],
        },
        "scorer_class": "app.analytics.scoring.WeightedAverageScorer",
    },
]


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------

async def _already_seeded(session, model_cls) -> bool:
    """Return True if there are existing rows for *model_cls*."""
    result = await session.execute(select(model_cls).limit(1))
    return result.scalar_one_or_none() is not None


async def _bulk_insert(session, model_cls, rows: list[dict]) -> None:
    """Insert *rows* into *model_cls* using SQLAlchemy bulk insert."""
    await session.execute(model_cls.__table__.insert(), rows)


async def seed_all(session) -> None:
    """
    Idempotently seed assessment_library, metric_registry, and score_registry.

    Usage (e.g. inside an Alembic migration)::

        from alembic.seeds.seed_registry_data import seed_all
        seed_all(session)
    """
    if await _already_seeded(session, AssessmentLibrary):
        print("assessment_library already seeded – skipping.")
    else:
        await _bulk_insert(session, AssessmentLibrary, ASSESSMENT_LIBRARY_SEED)
        await session.flush()
        print(f"Seeded {len(ASSESSMENT_LIBRARY_SEED)} rows into assessment_library.")

    if await _already_seeded(session, MetricRegistry):
        print("metric_registry already seeded – skipping.")
    else:
        await _bulk_insert(session, MetricRegistry, METRIC_REGISTRY_SEED)
        await session.flush()
        print(f"Seeded {len(METRIC_REGISTRY_SEED)} rows into metric_registry.")

    if await _already_seeded(session, ScoreRegistry):
        print("score_registry already seeded – skipping.")
    else:
        await _bulk_insert(session, ScoreRegistry, SCORE_REGISTRY_SEED)
        await session.flush()
        print(f"Seeded {len(SCORE_REGISTRY_SEED)} rows into score_registry.")


async def seed_all_from_factory(session_factory) -> None:
    """Convenience wrapper that opens/closes session via async context manager."""
    async with session_factory() as session:
        await seed_all(session)
        await session.commit()
