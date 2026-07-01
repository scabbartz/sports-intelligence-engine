"""
Pydantic schemas for Athlete CRUD operations.
"""
from datetime import date, datetime
from uuid import UUID
from pydantic import BaseModel, Field


class AthleteCreate(BaseModel):
    """Schema for creating a new athlete."""
    first_name: str = Field(..., max_length=128, description="Athlete's first name")
    last_name: str = Field(..., max_length=128, description="Athlete's last name")
    sport: str = Field(..., max_length=64, description="Sport discipline")
    gender: str = Field(..., max_length=16, description="Gender")
    date_of_birth: date = Field(..., description="Date of birth")
    institution_id: str | None = Field(None, max_length=128, description="External institution identifier")


class AthleteUpdate(BaseModel):
    """Schema for updating an existing athlete. All fields optional."""
    first_name: str | None = Field(None, max_length=128)
    last_name: str | None = Field(None, max_length=128)
    sport: str | None = Field(None, max_length=64)
    gender: str | None = Field(None, max_length=16)
    date_of_birth: date | None = None
    institution_id: str | None = Field(None, max_length=128)


class AthleteResponse(BaseModel):
    """Schema returned to clients for athlete data."""
    athlete_id: UUID
    first_name: str
    last_name: str
    sport: str
    gender: str
    date_of_birth: date
    institution_id: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
