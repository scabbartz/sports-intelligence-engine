"""
ProcessingService — triangulates per-camera 2D landmark streams into a 3D
skeleton via the session's calibration.toml.
"""
import logging
import os
import uuid

import numpy as np
from sqlalchemy import select

from app.core.config import settings
from app.db.session import async_session_factory
from app.models.camera import Camera, LandmarkFrame
from app.services import triangulation
from app.services.minio_client import MinIOClient

logger = logging.getLogger(__name__)

# Landmarks below this MediaPipe visibility score are treated as undetected
# for triangulation purposes.
_VISIBILITY_THRESHOLD = 0.5

# The ChArUco board (and therefore the calibration's translation units) is
# defined in meters; downstream metric calculators (e.g. KneeAlignmentCalculator,
# HeightCalculator) expect millimeters.
_METERS_TO_MM = 1000.0

# Approximate frame rate of the live WebSocket pose stream (matches
# single_camera_finalizer's _STREAM_FPS / the frontend capture interval).
_STREAM_FPS = 7.0


class ProcessingService:
    """Triangulate a remote multi-camera session's recorded landmarks into 3D."""

    EXPECTED_KEYPOINTS = triangulation.EXPECTED_KEYPOINTS

    def __init__(self, minio_client: MinIOClient | None = None):
        self.minio = minio_client or MinIOClient()

    async def process_motion_capture(self, session_id: uuid.UUID) -> np.ndarray:
        """Triangulate + post-process this session's recording into a 3D skeleton.

        Returns the post-processed ``(num_frames, 33, 3)`` skeleton array, in
        millimeters. Also uploads it to MinIO at
        ``recordings/{session_id}/skeleton_3d.npy`` and writes a local copy.
        """
        session_dir = os.path.join(settings.storage_path, str(session_id))
        os.makedirs(session_dir, exist_ok=True)
        local_calib = os.path.join(session_dir, "calibration.toml")

        calib_key = f"calibrations/{session_id}/calibration.toml"
        if not await self.minio.file_exists(calib_key):
            raise FileNotFoundError(f"Calibration file not found in MinIO: {calib_key}")
        await self.minio.download_file(calib_key, local_calib)

        camera_group = triangulation.load_camera_group(local_calib)
        position_to_index = {cam.get_name(): i for i, cam in enumerate(camera_group.cameras)}

        async with async_session_factory() as db:
            result = await db.execute(
                select(Camera)
                .where(Camera.session_id == session_id)
                .order_by(Camera.position)
            )
            cameras = result.scalars().all()

            remote_cameras = [c for c in cameras if c.position in position_to_index]
            if len(remote_cameras) != len(camera_group.cameras):
                raise RuntimeError(
                    f"calibration.toml has {len(camera_group.cameras)} camera(s) but "
                    f"only {len(remote_cameras)} matching camera row(s) were found "
                    f"for session {session_id}"
                )

            per_camera_frames = []
            for camera in remote_cameras:
                frame_result = await db.execute(
                    select(LandmarkFrame)
                    .where(
                        LandmarkFrame.session_id == session_id,
                        LandmarkFrame.camera_id == camera.camera_id,
                    )
                    .order_by(LandmarkFrame.frame_number)
                )
                per_camera_frames.append(frame_result.scalars().all())

        num_frames = min((len(f) for f in per_camera_frames), default=0)
        if num_frames == 0:
            raise RuntimeError(f"No landmark frames recorded for session {session_id}")

        num_cameras = len(remote_cameras)
        points_2d_px = np.full(
            (num_cameras, num_frames, triangulation.EXPECTED_KEYPOINTS, 2), np.nan
        )

        for camera, frames in zip(remote_cameras, per_camera_frames):
            cam_index = position_to_index[camera.position]
            width, height = camera.intrinsics_json["image_size"]
            for frame_index in range(num_frames):
                landmarks = frames[frame_index].landmark_data_json.get("landmarks") or []
                if len(landmarks) != triangulation.EXPECTED_KEYPOINTS:
                    continue
                for kp, (x, y, _z, visibility) in enumerate(landmarks):
                    if visibility < _VISIBILITY_THRESHOLD:
                        continue
                    points_2d_px[cam_index, frame_index, kp, 0] = x * width
                    points_2d_px[cam_index, frame_index, kp, 1] = y * height

        logger.info(
            "Triangulating session %s: %d cameras x %d frames",
            session_id, num_cameras, num_frames,
        )
        spatial_xyz, _reprojection_error = triangulation.triangulate_skeleton(camera_group, points_2d_px)

        skeleton_mm = spatial_xyz * _METERS_TO_MM
        skeleton_processed = triangulation.postprocess_skeleton(skeleton_mm, fps=_STREAM_FPS)

        valid, message = triangulation.validate_skeleton_array(skeleton_processed)
        if not valid:
            raise ValueError(f"Skeleton validation failed: {message}")

        output_npy = os.path.join(session_dir, "skeleton_3d.npy")
        np.save(output_npy, skeleton_processed)
        object_key = f"recordings/{session_id}/skeleton_3d.npy"
        await self.minio.upload_file(object_key, output_npy)

        logger.info("Processing complete for session %s. Output: %s", session_id, object_key)
        return skeleton_processed
