import secrets
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import AnyHttpUrl, PostgresDsn, RedisDsn, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="./.env.dev", env_ignore_empty=True, extra="ignore", frozen=True
    )

    APP_NAME: str = "Vriddhi"
    PROJECT_NAME: str = "vriddhi"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"
    BASE_URL: AnyHttpUrl | None = None
    FRONTEND_HOST: str = "localhost:5173"
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    # Security
    SECRET_KEY: str = secrets.token_urlsafe(32)
    ALGORITHM: str = "HS256"

    # Database
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str = "vriddhi"
    DB_PASSWORD: str = "vriddhi"
    DB_NAME: str = "vriddhi"
    TEST_DB_NAME: str = "vriddhi_test"

    @computed_field
    @property
    def DATABASE_URL(self: Self) -> PostgresDsn:
        """
        Async DSN - postgresql+asyncpg - for SQLALchemy AsyncSession.
        """
        return PostgresDsn.build(
            scheme="postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            path=self.DB_NAME,
        )

    @computed_field
    @property
    def DATABASE_URL_SYNC(self: Self) -> PostgresDsn:
        """
        Sync DSN - postgresql - for native asyncpg API
        """
        return PostgresDsn.build(
            scheme="postgresql",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            path=self.DB_NAME,
        )

    @computed_field
    @property
    def TEST_DATABASE_URL(self: Self) -> PostgresDsn:
        """
        Async-compatible PostgreSQL DSN for the test database.
        Identical connection parameters as the app DB but targets TEST_DB_NAME,
        ensuring test runs never touch application data.

        Used in conftest.py — never referenced by application code directly.
        """
        return PostgresDsn.build(
            scheme="postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            path=self.TEST_DB_NAME,
        )

    @computed_field
    @property
    def TEST_DATABASE_URL_SYNC(self: Self) -> PostgresDsn:
        """
        Sync DSN for the test database. Never referenced by app code.
        """
        return PostgresDsn.build(
            scheme="postgresql",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            path=self.TEST_DB_NAME,
        )

    @model_validator(mode="after")
    def validate_db_names_differ(self: Self) -> Self:
        """
        Guard against `DB_NAME` and `TEST_DB_NAME` being set to the same value.
        If they match, a test run would truncate or corrupt application data.
        """
        if self.DB_NAME == self.TEST_DB_NAME:
            raise ValueError(
                "DB_NAME and TEST_DB_NAME must be different databases. "
                "Having them point to the same DB risks test runs corrupting "
                "application data."
            )
        return self

    # Logging
    LOG_FILE: str | None = None

    # Raw Data Storage
    RAW_DATA_DIR: Path = Path("data/raw")

    # NSE HTTP session
    NSE_TIMEOUT_TOTAL: float = 30.0  # seconds — total request timeout
    NSE_TIMEOUT_CONNECT: float = 10.0  # seconds — connection timeout only
    NSE_MAX_CONNECTIONS: int = 20
    NSE_KEEPALIVE: int = 10

    # Fetcher retry / backoff
    NSE_MAX_RETRIES: int = 3
    NSE_BACKOFF_BASE: float = 2.0  # delay = backoff_base ** attempt, capped at 60s

    # Redis
    REDIS_URL: RedisDsn = RedisDsn("redis://localhost:6379/0")

    # Backfill concurrency
    PIPELINE_CONCURRENCY: int = 8  # asyncio.Semaphore value for download_range

    # API pagination
    PAGINATION_DEFAULT_PAGE_SIZE: int = 100
    PAGINATION_MAX_PAGE_SIZE: int = 500


# NOTE: Singleton Instance
settings: Final = Settings()
