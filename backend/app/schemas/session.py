"""
Pydantic schemas for AssessmentSession, Camera configs, and related responses.
"""
from datetime import date, datetime
from uuid import UUID
from pydantic import BaseModel, Field


class CameraConfig(BaseModel):
    """Camera configuration sent when creating a session."""
    camera_name: str = Field(..., max_length=64, description="Human-readable camera label")
    position: str = Field(
        ...,
        max_length=32,
        description="Camera position: Front, Left, Right, Rear, or Overhead",
    )
    serial_number: str | None = Field(None, max_length=128, description="Camera serial number")
    resolution: str = Field(..., max_length=32, description="Resolution string e.g. '1920x1080'")
    fps: int = Field(..., gt=0, description="Frames per second")


class SessionCreate(BaseModel):
    """Schema for creating a new assessment session."""
    athlete_id: UUID = Field(..., description="UUID of the athlete")
    assessment_type: str = Field(
        ...,
        max_length=64,
        description="Assessment type ID (must exist in assessment_library and be active)",
    )
    operator_id: str | None = Field(None, max_length=128, description="Operator identifier")
    camera_configs: list[CameraConfig] | None = Field(
        None, description="Optional camera configurations to create alongside the session"
    )


class SessionStatusUpdate(BaseModel):
    """Schema for updating a session's status."""
    status: str = Field(..., description="New status for the session")


class CameraResponse(BaseModel):
    """Schema returned for camera data."""
    camera_id: UUID
    session_id: UUID
    camera_name: str
    position: str
    serial_number: str | None
    resolution: str
    fps: int
    created_at: datetime
    connection_status: str
    is_remote: bool
    has_intrinsics: bool
    expires_at: datetime | None

    model_config = {"from_attributes": True}


class MetricResponse(BaseModel):
    """Schema returned for a computed metric."""
    metric_id: UUID
    metric_name: str
    metric_value: float | None
    unit: str
    status: str
    frame_start: int | None
    frame_end: int | None

    model_config = {"from_attributes": True}


class ScoreResponse(BaseModel):
    """Schema returned for a computed score."""
    score_id: UUID
    score_name: str
    score_value: float | None
    status: str

    model_config = {"from_attributes": True}


class SessionResponse(BaseModel):
    """Schema returned to clients for session data."""
    session_id: UUID
    athlete_id: UUID
    athlete_name: str | None = None
    assessment_type: str
    assessment_name: str | None = None
    assessment_date: date
    operator_id: str | None
    status: str
    calibration_status: str | None
    processing_status: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SessionDetailResponse(SessionResponse):
    """Session response including related objects."""
    cameras: list[CameraResponse] = []
    metrics: list[MetricResponse] = []
    scores: list[ScoreResponse] = []


class LandmarkFrameMetricsResponse(BaseModel):
    """Per-frame joint-angle metrics captured during live streaming."""
    frame_number: int
    timestamp: datetime
    metrics: dict[str, float]
