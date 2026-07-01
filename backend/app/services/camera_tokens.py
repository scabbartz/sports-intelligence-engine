"""
Lifecycle helpers for remote camera connection tokens.

Tokens are opaque, single-purpose, and tied to a session: a camera link is
only valid while it has a matching, unexpired ``token_hash`` AND the parent
session is still accepting connections (not COMPLETED/FAILED).
"""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_token
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.models.camera import Camera, CameraConnectionStatus


class TokenValidationError(Exception):
    """Raised when a camera connection token is missing, invalid, expired, or revoked."""


async def validate_connection_token(db: AsyncSession, camera_id: UUID, raw_token: str) -> Camera:
    """Return the Camera row if `raw_token` is a currently-valid connection token.

    Raises TokenValidationError otherwise (caller should close the WS with code 1008).
    """
    camera = await db.get(Camera, camera_id)
    if camera is None:
        raise TokenValidationError("Camera not found")
    if not camera.token_hash or camera.token_hash != hash_token(raw_token):
        raise TokenValidationError("Invalid token")
    if camera.expires_at is None or camera.expires_at < datetime.now(timezone.utc):
        raise TokenValidationError("Token expired")

    session = await db.get(AssessmentSession, camera.session_id)
    if session is None or session.status in (SessionStatus.COMPLETED, SessionStatus.FAILED):
        raise TokenValidationError("Session is no longer accepting connections")

    return camera


async def invalidate_session_tokens(db: AsyncSession, session_id: UUID) -> None:
    """Revoke every camera connection token for a session.

    Called when a session reaches COMPLETED/FAILED, or when an operator ends
    a session early. Sets connection_status=EXPIRED and clears token_hash so
    no further /ws/capture connections can authenticate.
    """
    await db.execute(
        update(Camera)
        .where(Camera.session_id == session_id)
        .values(connection_status=CameraConnectionStatus.EXPIRED.value, token_hash=None)
    )
    await db.commit()
