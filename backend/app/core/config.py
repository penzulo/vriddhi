from typing import Final, Literal, Self

from pydantic import AnyHttpUrl, PostgresDsn, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="./.env.dev", env_ignore_empty=True, extra="ignore", frozen=True
    )

    APP_NAME: str = "Vriddhi"
    PROJECT_NAME: str
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"
    BASE_URL: AnyHttpUrl | None = None
    FRONTEND_HOST: str = "localhost:5173"

    # Security
    SECRET_KEY: str
    ALGORITHM: str = "HS256"

    # Database
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_USER: str
    DB_PASSWORD: str
    DB_NAME: str
    TEST_DB_NAME: str

    @computed_field
    @property
    def DATABASE_URL(self: Self) -> PostgresDsn:
        """
        Async-compatible PostgreSQL DSN for the application database.
        Users the asyncpg driver - required for SQLAlchemy AsyncSession.

        Scheme: postgresql+asyncpg://user:password@host:port/dbname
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
        Sync-compatible PostgreSQL DSN for the application database.
        Users the psycopg3 driver - required for SQLAlchemy AsyncSession.

        Scheme: postgresql+asyncpg://user:password@host:port/dbname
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
        Sync-compatible PostgreSQL DSN for the test database.
        Identical connection parameters as the app DB but targets TEST_DB_NAME,
        ensuring test runs never touch application data.

        Used in conftest.py — never referenced by application code directly.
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
                + "Having them point to the same DB risks test runs corrupting "
                + "application data."
            )
        return self


# NOTE: Singleton Instance
settings: Final = Settings()  # pyright: ignore[reportCallIssue]  # ty:ignore[missing-argument]
