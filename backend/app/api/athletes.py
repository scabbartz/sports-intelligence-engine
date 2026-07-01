"""
Athletes API — CRUD endpoints for athlete management.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.athlete import Athlete
from app.schemas.athlete import AthleteCreate, AthleteUpdate, AthleteResponse

router = APIRouter(prefix="/athletes", tags=["athletes"])


@router.post("", response_model=AthleteResponse, status_code=status.HTTP_201_CREATED)
async def create_athlete(
    payload: AthleteCreate,
    db: AsyncSession = Depends(get_db),
) -> Athlete:
    """Create a new athlete."""
    athlete = Athlete(**payload.model_dump())
    db.add(athlete)
    await db.commit()
    await db.refresh(athlete)
    return athlete


@router.get("", response_model=list[AthleteResponse])
async def list_athletes(
    sport: str | None = Query(None, description="Filter by sport"),
    db: AsyncSession = Depends(get_db),
) -> list[Athlete]:
    """List all athletes, optionally filtered by sport."""
    stmt = select(Athlete).order_by(Athlete.created_at.desc())
    if sport:
        stmt = stmt.where(Athlete.sport == sport)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/{athlete_id}", response_model=AthleteResponse)
async def get_athlete(
    athlete_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Athlete:
    """Get a single athlete by ID."""
    result = await db.execute(select(Athlete).where(Athlete.athlete_id == athlete_id))
    athlete = result.scalar_one_or_none()
    if athlete is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Athlete {athlete_id} not found",
        )
    return athlete


@router.patch("/{athlete_id}", response_model=AthleteResponse)
async def update_athlete(
    athlete_id: UUID,
    payload: AthleteUpdate,
    db: AsyncSession = Depends(get_db),
) -> Athlete:
    """Update an existing athlete. Only provided fields are changed."""
    result = await db.execute(select(Athlete).where(Athlete.athlete_id == athlete_id))
    athlete = result.scalar_one_or_none()
    if athlete is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Athlete {athlete_id} not found",
        )

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update",
        )

    for field, value in update_data.items():
        setattr(athlete, field, value)

    await db.commit()
    await db.refresh(athlete)
    return athlete
