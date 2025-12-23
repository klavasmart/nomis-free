"""Configuration helpers for the Nomis web API."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .cors import DEFAULT_CORS_ORIGINS, finalize_cors_origins


def _csv_env(name: str, fallback: list[str]) -> list[str]:
    raw = os.getenv(name)
    if not raw:
        return fallback
    return [item.strip() for item in raw.split(',') if item.strip()]


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_prefix="NOMIS_WEB_", case_sensitive=False)

    database_url: str = Field(
        default_factory=lambda: f"sqlite:///{Path('storage/nomis_web.db').resolve()}"
    )
    storage_dir: Path = Field(default_factory=lambda: Path("storage/files"))
    browse_cache_dir: Path = Field(default_factory=lambda: Path("storage/browse_cache"))
    cors_origins: list[str] = Field(default_factory=lambda: list(DEFAULT_CORS_ORIGINS))
    max_upload_mb: int = Field(default=20, ge=1)
    upload_allowlist: list[str] = Field(
        default_factory=lambda: ["application/pdf", "text/plain", "text/markdown", "image/png", "image/jpeg"]
    )
    browse_allowlist: list[str] = Field(default_factory=lambda: ["example.com"])
    rate_limit_per_min: int = Field(default=60, ge=1)
    rate_limit_sse_rph: int = Field(default=30, ge=1)
    max_sse_per_ip: int = Field(default=3, ge=1)
    rate_limit_disable_local: bool = Field(default=True)
    security_headers_enable: bool = Field(default=True)
    content_security_policy: str | None = None

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _coerce_cors_origins(cls, value):  # type: ignore[override]
        origins = finalize_cors_origins(value, allow_credentials=True, default=DEFAULT_CORS_ORIGINS)
        return origins or list(DEFAULT_CORS_ORIGINS)


settings: Final[Settings] = Settings()
settings.storage_dir.mkdir(parents=True, exist_ok=True)
settings.browse_cache_dir.mkdir(parents=True, exist_ok=True)

# Override from plain env names when provided
settings.max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", settings.max_upload_mb))
settings.upload_allowlist = _csv_env("ALLOWED_MIME", settings.upload_allowlist)
settings.rate_limit_per_min = int(os.getenv("RATE_LIMIT_RPM", settings.rate_limit_per_min))
settings.rate_limit_sse_rph = int(os.getenv("RATE_LIMIT_SSE_RPH", settings.rate_limit_sse_rph))
settings.max_sse_per_ip = int(os.getenv("MAX_SSE_PER_IP", settings.max_sse_per_ip))
settings.rate_limit_disable_local = os.getenv("RATE_LIMIT_DISABLE_LOCAL", "1" if settings.rate_limit_disable_local else "0") not in {"0", "false", "False"}
settings.security_headers_enable = os.getenv("SECURITY_HEADERS_ENABLE", "1") not in {"0", "false", "False"}
settings.content_security_policy = os.getenv("CONTENT_SECURITY_POLICY", settings.content_security_policy)
settings.browse_allowlist = _csv_env("BROWSE_ALLOWLIST", settings.browse_allowlist)
