"""
Camera, VideoRecording, LandmarkFrame, SkeletonFrame models.
"""
import enum
import uuid
from datetime import datetime
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, func, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class CameraConnectionStatus(str, enum.Enum):
    """Lifecycle of a remote camera's connection link.

    Stored as a plain string column (not a Postgres enum type) so new
    statuses can be added without an enum-altering migration.
    """

    PENDING = "PENDING"
    CONNECTED = "CONNECTED"
    CALIBRATING = "CALIBRATING"
    CALIBRATED = "CALIBRATED"
    CALIBRATING_EXTRINSIC = "CALIBRATING_EXTRINSIC"
    RECORDING = "RECORDING"
    DONE = "DONE"
    EXPIRED = "EXPIRED"


class Camera(Base):
    __tablename__ = "cameras"

    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_sessions.session_id"), nullable=False
    )
    camera_name: Mapped[str] = mapped_column(String(64), nullable=False)
    position: Mapped[str] = mapped_column(String(32), nullable=False)
    serial_number: Mapped[str | None] = mapped_column(String(128))
    resolution: Mapped[str] = mapped_column(String(32))
    fps: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # ── Remote camera connection lifecycle ──────────────────────────────
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    connection_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=CameraConnectionStatus.PENDING.value,
        server_default=CameraConnectionStatus.PENDING.value,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    intrinsics_json: Mapped[dict | None] = mapped_column(JSON)

    session: Mapped["AssessmentSession"] = relationship(back_populates="cameras")
    recordings: Mapped[list["VideoRecording"]] = relationship(back_populates="camera")

    @property
    def is_remote(self) -> bool:
        """True if this camera connects via a remote-device link (Phase 1+)."""
        return self.token_hash is not None or self.connection_status != CameraConnectionStatus.PENDING.value

    @property
    def has_intrinsics(self) -> bool:
        return self.intrinsics_json is not None


class VideoRecording(Base):
    __tablename__ = "video_recordings"

    recording_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_sessions.session_id"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cameras.camera_id"), nullable=False
    )
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    duration: Mapped[float] = mapped_column(Float)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="RECORDED")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    session: Mapped["AssessmentSession"] = relationship(back_populates="recordings")
    camera: Mapped["Camera"] = relationship(back_populates="recordings")


class LandmarkFrame(Base):
    __tablename__ = "landmark_frames"

    frame_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_sessions.session_id"), nullable=False
    )
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cameras.camera_id"), nullable=True
    )
    frame_number: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    landmark_data_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    session: Mapped["AssessmentSession"] = relationship(back_populates="landmark_frames")


class SkeletonFrame(Base):
    __tablename__ = "skeleton_frames"

    frame_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assessment_sessions.session_id"), nullable=False
    )
    frame_number: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    skeleton_data_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    session: Mapped["AssessmentSession"] = relationship(back_populates="skeleton_frames")
