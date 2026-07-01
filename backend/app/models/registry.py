"""
Registry tables — the anti-hallucination backbone.
Read-only at runtime. Seeded via Alembic migrations.
"""
from datetime import datetime
from sqlalchemy import String, Float, DateTime, Text, Boolean, Integer, func, JSON, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class AssessmentLibrary(Base):
    __tablename__ = "assessment_library"

    assessment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    assessment_name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    minimum_cameras: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MetricRegistry(Base):
    __tablename__ = "metric_registry"
    __table_args__ = (
        CheckConstraint("valid_range_min < valid_range_max", name="valid_range_check"),
    )

    metric_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    metric_name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    formula: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    assessment_type: Mapped[str] = mapped_column(
        String(64), nullable=False
    )
    valid_range_min: Mapped[float] = mapped_column(Float, nullable=False)
    valid_range_max: Mapped[float] = mapped_column(Float, nullable=False)
    calculator_class: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ScoreRegistry(Base):
    __tablename__ = "score_registry"
    __table_args__ = (
        CheckConstraint("output_range_min < output_range_max", name="output_range_check"),
    )

    score_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    score_name: Mapped[str] = mapped_column(String(128), nullable=False)
    assessment_type: Mapped[str] = mapped_column(String(64), nullable=False)
    output_range_min: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    output_range_max: Mapped[float] = mapped_column(Float, nullable=False, default=100)
    formula_type: Mapped[str] = mapped_column(String(32), nullable=False)
    formula_config: Mapped[dict] = mapped_column(JSON, nullable=False)
    scorer_class: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
