"""
CalibrationService — builds calibration.toml from per-camera ChArUco data.

All cameras see the same static physical board during the extrinsic
calibration window (``app.api.session_controls._run_extrinsic_calibration``),
so each camera's independently-computed ``solvePnP`` result (board -> camera
transform, using that camera's intrinsics from ``intrinsics_json`` and the
buffered detections from ``app.services.charuco_calibration``) directly *is*
that camera's extrinsics in aniposelib's convention (world frame = board
frame). No cross-camera bundle adjustment is needed.
"""
import json
import logging
import os
import uuid

import cv2
import numpy as np
from sqlalchemy import select

from app.core.config import settings
from app.db.session import async_session_factory
from app.models import AssessmentSession
from app.models.camera import Camera
from app.services.charuco_calibration import get_charuco_board
from app.services.minio_client import MinIOClient

logger = logging.getLogger(__name__)


class CalibrationService:
    """Build calibration.toml from buffered ChArUco extrinsic detections."""

    def __init__(self, minio_client: MinIOClient | None = None):
        self.minio = minio_client or MinIOClient()

    async def calibrate_cameras(
        self,
        session_id: uuid.UUID,
        camera_configs: list[dict] | None = None,
    ) -> None:
        """Build ``calibration.toml`` for every calibrated remote camera.

        Reads each camera's buffered extrinsic detections from
        ``{storage_path}/{session_id}/calibration_frames/camera_{position}_extrinsic.json``
        (written by ``charuco_calibration.save_extrinsic_buffer``) plus its
        intrinsic calibration (``Camera.intrinsics_json``), solves each
        camera's pose relative to the shared board via ``cv2.solvePnP``, and
        assembles an ``aniposelib.cameras.CameraGroup``.

        Uploads the result to MinIO at
        ``calibrations/{session_id}/calibration.toml`` and sets
        ``session.calibration_status`` to ``"VALID"`` or ``"FAILED"``.
        """
        session_dir = os.path.join(settings.storage_path, str(session_id))
        frames_dir = os.path.join(session_dir, "calibration_frames")
        calibration_toml = os.path.join(session_dir, "calibration.toml")

        try:
            async with async_session_factory() as db:
                session = await db.get(AssessmentSession, session_id)
                if session is None:
                    raise ValueError(f"Session {session_id} not found")

                result = await db.execute(
                    select(Camera)
                    .where(Camera.session_id == session_id)
                    .order_by(Camera.position)
                )
                cameras = result.scalars().all()

            remote_cameras = [c for c in cameras if c.intrinsics_json is not None]
            if len(remote_cameras) < 2:
                raise RuntimeError(
                    f"Need at least 2 intrinsically-calibrated cameras to build "
                    f"calibration.toml, got {len(remote_cameras)}"
                )

            from aniposelib.cameras import Camera as AniposeCamera, CameraGroup

            board = get_charuco_board()
            anipose_cameras = []

            for camera in remote_cameras:
                buffer_path = os.path.join(
                    frames_dir, f"camera_{camera.position}_extrinsic.json"
                )
                if not os.path.exists(buffer_path):
                    raise FileNotFoundError(
                        f"Missing extrinsic calibration data for camera "
                        f"'{camera.position}': {buffer_path}"
                    )

                with open(buffer_path) as f:
                    buffer = json.load(f)

                detections = buffer.get("detections") or []
                if not detections:
                    raise RuntimeError(
                        f"No ChArUco detections captured during extrinsic "
                        f"calibration for camera '{camera.position}'"
                    )

                # Use the detection with the most corners for the most
                # accurate solvePnP estimate.
                best = max(detections, key=lambda d: len(d["charuco_ids"]))
                corners = np.array(best["charuco_corners"], dtype=np.float32).reshape(-1, 1, 2)
                ids = np.array(best["charuco_ids"], dtype=np.int32).reshape(-1, 1)

                obj_points, img_points = board.matchImagePoints(corners, ids)
                if obj_points is None or len(obj_points) < 4:
                    raise RuntimeError(
                        f"Not enough ChArUco correspondences for camera "
                        f"'{camera.position}'"
                    )

                intrinsics = camera.intrinsics_json
                camera_matrix = np.array(intrinsics["camera_matrix"], dtype=np.float64)
                dist_coeffs = np.array(intrinsics["dist_coeffs"], dtype=np.float64)
                image_size = tuple(intrinsics["image_size"])

                ok, rvec, tvec = cv2.solvePnP(obj_points, img_points, camera_matrix, dist_coeffs)
                if not ok:
                    raise RuntimeError(f"solvePnP failed for camera '{camera.position}'")

                anipose_cameras.append(AniposeCamera(
                    matrix=camera_matrix,
                    dist=dist_coeffs,
                    size=image_size,
                    rvec=rvec.flatten(),
                    tvec=tvec.flatten(),
                    name=camera.position,
                ))

            camera_group = CameraGroup(anipose_cameras)
            os.makedirs(session_dir, exist_ok=True)
            camera_group.dump(calibration_toml)

            object_key = f"calibrations/{session_id}/calibration.toml"
            await self.minio.upload_file(object_key, calibration_toml)

            async with async_session_factory() as db:
                session = await db.get(AssessmentSession, session_id)
                if session is None:
                    raise ValueError(f"Session {session_id} not found")
                session.calibration_status = "VALID"
                session.calibration_file_path = object_key
                await db.commit()

            logger.info(
                "Calibration completed for session %s (%d cameras)",
                session_id, len(anipose_cameras),
            )

        except Exception as exc:
            logger.error("Calibration failed for session %s: %s", session_id, exc)
            async with async_session_factory() as db:
                session = await db.get(AssessmentSession, session_id)
                if session is not None:
                    session.calibration_status = "FAILED"
                    await db.commit()
            raise
