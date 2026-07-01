"""
Reports API — retrieve and trigger generation of assessment reports.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.assessment_session import AssessmentSession
from app.models.metrics import Report
from app.services.report_service import ReportService
from app.services.minio_client import get_presigned_url

router = APIRouter(tags=["reports"])


class ReportResponse(BaseModel):
    report_id: UUID
    session_id: UUID
    pdf_url: str
    narrative_text: str | None
    generated_at: str

    model_config = {"from_attributes": True}


class ReportTriggerResponse(BaseModel):
    session_id: UUID
    status: str
    message: str


@router.get(
    "/sessions/{session_id}/report",
    response_model=ReportResponse,
)
async def get_report(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """
    Retrieve the most recent report for a session.

    Returns report metadata including a presigned PDF download URL.
    """
    # Check session exists
    session_result = await db.execute(
        select(AssessmentSession).where(AssessmentSession.session_id == session_id)
    )
    if session_result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    # Get most recent report
    result = await db.execute(
        select(Report)
        .where(Report.session_id == session_id)
        .order_by(Report.generated_at.desc())
        .limit(1)
    )
    report = result.scalar_one_or_none()

    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No report found for session {session_id}",
        )

    pdf_url = await get_presigned_url(report.pdf_path)

    return ReportResponse(
        report_id=report.report_id,
        session_id=report.session_id,
        pdf_url=pdf_url,
        narrative_text=report.narrative_text,
        generated_at=report.generated_at.isoformat() if report.generated_at else "",
    )


@router.post(
    "/sessions/{session_id}/report",
    response_model=ReportTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_report_generation(
    session_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> ReportTriggerResponse:
    """
    Trigger async report generation for a session.

    Returns immediately with status=PROCESSING.
    The actual report generation runs in a background task (production would use Celery).
    """
    # Check session exists and is COMPLETED
    result = await db.execute(
        select(AssessmentSession).where(AssessmentSession.session_id == session_id)
    )
    session = result.scalar_one_or_none()

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    if session.status.value != "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session must be COMPLETED to generate a report. Current status: {session.status.value}",
        )

    # Schedule background generation
    async def _generate_in_background():
        from app.db.session import async_session_factory
        async with async_session_factory() as bg_db:
            svc = ReportService(bg_db)
            try:
                await svc.generate_report(session_id)
            except Exception as exc:
                # Log the error — in production this would go to a proper logger
                print(f"Report generation failed for session {session_id}: {exc}")

    background_tasks.add_task(_generate_in_background)

    return ReportTriggerResponse(
        session_id=session_id,
        status="PROCESSING",
        message="Report generation started. Poll GET /sessions/{session_id}/report for the result.",
    )
