"""
SIE Backend configuration via pydantic-settings.
Reads from .env file with sensible dev defaults.
"""
import sys
from pydantic_settings import BaseSettings

_env_file = ".env.win" if sys.platform == "win32" else ".env"


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://sie_user:sie_dev_password@localhost:5432/sie"
    database_url_sync: str = "postgresql+psycopg2://sie_user:sie_dev_password@localhost:5432/sie"

    # Redis / Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # MinIO
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "sie_admin"
    minio_secret_key: str = "sie_minio_password"
    minio_bucket: str = "sie-data"
    minio_secure: bool = False

    # Storage
    storage_path: str = "./data"
    temp_path: str = "/tmp/sie"

    # Camera defaults
    camera_count: int = 3
    camera_min_resolution_width: int = 1280
    camera_min_resolution_height: int = 720
    camera_min_fps: int = 15
    camera_sync_tolerance_ms: int = 50

    # MediaPipe
    mediapipe_model_complexity: int = 1

    # App
    app_name: str = "SIE Backend"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Remote camera connections
    camera_link_ttl_hours: int = 4
    frontend_base_url: str = "http://localhost:3000"

    # ChArUco calibration
    extrinsic_calibration_window_seconds: int = 8

    model_config = {"env_file": _env_file, "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
