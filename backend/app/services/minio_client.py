"""
MinIO storage utility — async upload, and presigned URL generation.
"""
import asyncio
import io
import logging
from datetime import timedelta

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

logger = logging.getLogger(__name__)


def _get_client() -> Minio:
    """Return a Minio client configured from settings."""
    client = Minio(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )
    # Ensure bucket exists
    try:
        if not client.bucket_exists(settings.minio_bucket):
            client.make_bucket(settings.minio_bucket)
            logger.info("Created bucket: %s", settings.minio_bucket)
    except S3Error as exc:
        logger.error("Failed to ensure bucket %s: %s", settings.minio_bucket, exc)
        raise
    return client


async def upload_bytes(
    object_key: str,
    data: bytes,
    content_type: str = "application/octet-stream",
) -> str:
    """
    Upload raw bytes to MinIO. Returns the object key.

    Offloaded to a thread to avoid blocking the async event loop.
    """
    def _upload():
        client = _get_client()
        client.put_object(
            bucket_name=settings.minio_bucket,
            object_name=object_key,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return object_key

    return await asyncio.to_thread(_upload)


async def get_presigned_url(object_key: str, expiry_seconds: int = 3600) -> str:
    """
    Generate a presigned download URL for an object (default 1-hour expiry).

    Offloaded to a thread to avoid blocking the async event loop.
    """
    def _presign():
        client = _get_client()
        return client.presigned_get_object(
            bucket_name=settings.minio_bucket,
            object_name=object_key,
            expires=timedelta(seconds=expiry_seconds),
        )

    return await asyncio.to_thread(_presign)


class MinIOClient:
    """Wrapper class for MinIO operations — used by services that expect a class interface."""

    async def upload_bytes(self, object_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        return await upload_bytes(object_key, data, content_type)

    async def get_presigned_url(self, object_key: str, expiry_seconds: int = 3600) -> str:
        return await get_presigned_url(object_key, expiry_seconds)

    async def upload_file(self, object_key: str, file_path: str, content_type: str = "application/octet-stream") -> str:
        with open(file_path, "rb") as f:
            return await upload_bytes(object_key, f.read(), content_type)

    async def file_exists(self, object_key: str) -> bool:
        def _check() -> bool:
            client = _get_client()
            try:
                client.stat_object(settings.minio_bucket, object_key)
                return True
            except S3Error:
                return False

        return await asyncio.to_thread(_check)

    async def download_file(self, object_key: str, file_path: str) -> None:
        def _download() -> None:
            client = _get_client()
            client.fget_object(settings.minio_bucket, object_key, file_path)

        await asyncio.to_thread(_download)
