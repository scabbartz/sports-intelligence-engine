"""
AssessmentSession — ties an athlete, assessment type, and operator together.
"""
import uuid
from datetime import date, datetime
from sqlalchemy import String, Date, DateTime, ForeignKey, func, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
import enum


class SessionStatus(str, enum.Enum):
    CREATED = "CREATED"
    VALIDATED = "VALIDATED"
    RECORDING = "RECORDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    INVALID = "INVALID"


class AssessmentSession(Base):
    __tablename__ = "assessment_sessions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athletes.athlete_id"), nullable=False
    )
    assessment_type: Mapped[str] = mapped_column(
        String(64), ForeignKey("assessment_library.assessment_id"), nullable=False
    )
    assessment_date: Mapped[date] = mapped_column(Date, nullable=False, default=func.current_date())
    operator_id: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[SessionStatus] = mapped_column(
        SAEnum(SessionStatus), default=SessionStatus.CREATED, nullable=False
    )
    calibration_status: Mapped[str | None] = mapped_column(String(32))
    calibration_file_path: Mapped[str | None] = mapped_column(String(512))
    processing_status: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    athlete: Mapped["Athlete"] = relationship(back_populates="sessions")
    cameras: Mapped[list["Camera"]] = relationship(back_populates="session", lazy="selectin")
    recordings: Mapped[list["VideoRecording"]] = relationship(back_populates="session", lazy="selectin")
    landmark_frames: Mapped[list["LandmarkFrame"]] = relationship(back_populates="session", lazy="selectin")
    metrics: Mapped[list["Metric"]] = relationship(back_populates="session", lazy="selectin")
    scores: Mapped[list["Score"]] = relationship(back_populates="session", lazy="selectin")
    reports: Mapped[list["Report"]] = relationship(back_populates="session", lazy="selectin")
    skeleton_frames: Mapped[list["SkeletonFrame"]] = relationship(back_populates="session", lazy="selectin")
