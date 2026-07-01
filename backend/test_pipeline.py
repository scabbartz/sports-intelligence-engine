"""
SIE Pipeline — Quick Validation Test
=====================================
Tests camera detection and session status progression.
"""
import asyncio
import uuid
import sys
sys.path.insert(0, ".")

from app.db.session import async_session_factory
from app.models.assessment_session import AssessmentSession, SessionStatus
from app.services.camera_manager import CameraManager

SESSION_ID = uuid.UUID("5318f508-ea8e-442a-aec4-e17a46ac2f77")


async def test():
    print("=" * 50)
    print("SIE PIPELINE VALIDATION")
    print("=" * 50)

    # Load session
    async with async_session_factory() as db:
        session = await db.get(AssessmentSession, SESSION_ID)
        print(f"\nSession: {session.session_id}")
        print(f"Status: {session.status}")

    # Camera detection
    print("\n--- Camera Detection ---")
    manager = CameraManager()
    cameras = manager.detect_cameras()
    print(f"Detected: {len(cameras)} camera(s)")
    for c in cameras:
        print(f"  [{c['index']}] {c['name']}: {c['resolution']} @ {c['fps']}fps")

    if cameras:
        idx = cameras[0]["index"]
        validation = manager.validate_camera(idx)
        print(f"\nValidation of camera {idx}:")
        print(f"  Valid: {validation['valid']}")
        print(f"  Resolution: {validation['resolution']}")
        print(f"  FPS: {validation['fps']}")
        if not validation["valid"]:
            print(f"  Errors: {validation['errors']}")

        # Progress session state
        async with async_session_factory() as db:
            session = await db.get(AssessmentSession, SESSION_ID)
            if validation["valid"]:
                session.status = SessionStatus.VALIDATED
                session.processing_status = "Camera validated successfully"
                print("\nStatus → VALIDATED ✓")
            else:
                session.status = SessionStatus.INVALID
                session.processing_status = "; ".join(validation["errors"])
                print("\nStatus → INVALID ✗")
            await db.commit()

    print("=" * 50)


asyncio.run(test())
