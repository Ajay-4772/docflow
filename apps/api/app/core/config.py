"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    app_name: str = "vorzon-docs"
    log_level: str = "INFO"

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000"

    database_url: str = (
        "postgresql+psycopg://vorzon_docs_owner:vorzon_docs_dev_password_change_me@localhost:5432/vorzon_docs"
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return "postgresql+psycopg://" + value.removeprefix("postgres://")
            if value.startswith("postgresql://"):
                return "postgresql+psycopg://" + value.removeprefix("postgresql://")
        return value
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_access_key_id: str = "minioadmin"
    s3_secret_access_key: str = "minioadmin_change_me"
    s3_bucket_name: str = "vorzon-docs-private"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = False

    max_upload_size_bytes: int = 20 * 1024 * 1024  # 20 MB
    default_retention_days: int = 365

    llm_provider: str = "gemini"
    llm_model: str = "gemini-2.5-flash"
    extraction_strategy: str = "hybrid"
    gemini_api_key: str = ""
    global_llm_kill_switch: bool = False
    max_concurrent_jobs_per_org: int = 50

    sentry_dsn: str = ""

    super_admin_email: str = "admin@vorzondocs.local"
    super_admin_password: str = ""
    super_admin_secret: str = "dev-super-admin-secret-change-in-production"

    web_app_url: str = "http://localhost:3000"
    resend_api_key: str = ""
    resend_from_email: str = "Vorzon Docs <onboarding@resend.dev>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@vorzondocs.in"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
