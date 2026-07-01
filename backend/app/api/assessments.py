"""
Assessments API — read-only access to the AssessmentLibrary registry.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from datetime import datetime

from app.db.session import get_db
from app.models.registry import AssessmentLibrary

router = APIRouter(prefix="/assessments", tags=["assessments"])


class AssessmentResponse(BaseModel):
    """Read-only representation of an assessment type from the library."""
    assessment_id: str
    assessment_name: str
    description: str | None
    minimum_cameras: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


@router.get("", response_model=list[AssessmentResponse])
async def list_assessments(
    active_only: bool = False,
    db: AsyncSession = Depends(get_db),
) -> list[AssessmentLibrary]:
    """List assessment types from the library.

    Set *active_only=true* to return only currently active assessments.
    """
    stmt = select(AssessmentLibrary).order_by(AssessmentLibrary.assessment_id)
    if active_only:
        stmt = stmt.where(AssessmentLibrary.is_active.is_(True))
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{assessment_id}", response_model=AssessmentResponse)
async def get_assessment(
    assessment_id: str,
    db: AsyncSession = Depends(get_db),
) -> AssessmentLibrary:
    """Get a single assessment type by its ID."""
    result = await db.execute(
        select(AssessmentLibrary).where(AssessmentLibrary.assessment_id == assessment_id)
    )
    assessment = result.scalar_one_or_none()
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment '{assessment_id}' not found",
        )
    return assessment
