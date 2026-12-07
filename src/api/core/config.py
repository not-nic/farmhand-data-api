"""
Module containing the config / settings for the Farmhand Data API.
"""

import os

from pydantic import PostgresDsn, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseSettingsConfig(BaseSettings):
    """
    Shared settings for both Default & Unit Test settings.
    """

    PROJECT_NAME: str = "Farmhand Data API"
    VERSION: str = "0.1"
    API_V1_STR: str = "/api/v1"
    LOG_FORMAT: str = (
        "[%(asctime)s] - [%(levelname)s] - %(filename)s::%(funcName)s::%(lineno)s - %(message)s"
    )

    LOG_LEVEL: str = "INFO"
    ENABLE_MAP_DOWNLOADS: bool = False

    BASE_FS_URL: str = "https://www.farming-simulator.com"
    BASE_MODS_URL: str = f"{BASE_FS_URL}/mods.php"
    BASE_MOD_URL: str = f"{BASE_FS_URL}/mod.php"

    MAX_MAP_DOWNLOADS: int = 10
    MAX_ASSET_INGESTION_BATCH: int = 10
    MAX_VEHICLE_ASSET_INGESTION_BATCH: int = 500
    STALLED_DOWNLOAD_THRESHOLD_MINUTES: int = 30

    STREAM_MULTIPART_CHUNK_SIZE_MB: int = 32
    STREAM_MAX_CONCURRENCY: int = 2
    DOWNLOAD_CHUNK_SIZE_MB: int = 8

    SCHEDULER_THREAD_POOL_SIZE: int = 8
    DOWNLOAD_EXECUTOR_MAX_WORKERS: int = 4

    # Scheduled map tasks, named after their job ids. Set one to False to skip scheduling it.
    GET_NEW_MAPS: bool = True
    DOWNLOAD_PENDING_MAPS: bool = True
    EXTRACT_FILES_FROM_MAPS: bool = True
    PARSE_MAP_XML: bool = True
    PROCESS_MAP_DATA: bool = True
    GENERATE_MAP_ASSETS: bool = True
    PROCESS_INFO_LAYERS: bool = True
    RETRY_STALLED_DOWNLOADS: bool = True


class Settings(BaseSettingsConfig):
    """
    Default settings object for the application.
    """

    model_config = SettingsConfigDict(
        env_file="./.env",
        env_ignore_empty=True,
        extra="ignore",
    )

    POSTGRES_HOST: str
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    TESTING: bool = False

    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    AWS_REGION: str

    AWS_S3_INGEST_BUCKET_NAME: str
    AWS_S3_ASSETS_BUCKET_NAME: str
    AWS_S3_RESOURCES_BUCKET_NAME: str
    MINIO_PUBLIC_ENDPOINT_URL: str

    MINIO_ENDPOINT_URL: str | None = None

    APPLICATION_CONFIG: str = os.path.join("config", "application.yml")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def DATABASE_URL(self) -> PostgresDsn:
        return PostgresDsn.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            path=self.POSTGRES_DB,
        )


class TestSettings(BaseSettingsConfig):
    """
    Settings configuration used in unit tests.
    """

    DATABASE_URL: str = "sqlite:///./instance/testdb.sqlite"
    TESTING: bool = True

    AWS_ACCESS_KEY_ID: str = "farmhand-unit-test"
    AWS_SECRET_ACCESS_KEY: str = "farmhand-unit-test"
    AWS_REGION: str = "eu-west-2"

    AWS_S3_INGEST_BUCKET_NAME: str = "farmhand-unit-testing-bucket"
    AWS_S3_ASSETS_BUCKET_NAME: str = "farmhand-unit-testing-asset-bucket"
    AWS_S3_RESOURCES_BUCKET_NAME: str = "farmhand-unit-testing-resources-bucket"

    MINIO_ENDPOINT_URL: str | None = None
    MINIO_PUBLIC_ENDPOINT_URL: str = ""

    APPLICATION_CONFIG: str = os.path.join("config", "application.yml")

    BASE_FS_URL: str = "https://farmhand-unit-test.com"
    BASE_MODS_URL: str = f"{BASE_FS_URL}/mods.php"
    BASE_MOD_URL: str = f"{BASE_FS_URL}/mod.php"


def get_settings() -> BaseSettingsConfig:
    """
    Function to get the correct configuration based on the
    testing .env variable.
    :return: Setting or TestSettings configuration.
    """
    testing = os.getenv("TESTING", "").lower() == "true"
    return TestSettings() if testing else Settings()


settings = get_settings()
