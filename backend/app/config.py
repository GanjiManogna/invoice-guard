"""Application configuration with a stable local SQLite default."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit
from pydantic import Field, model_validator

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    invoiceguard_mode: str = Field(default="production", pattern="^(production|development)$")
    demo_access_code: str = Field(default="", repr=False)
    session_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    login_attempts_per_minute: int = Field(default=20, ge=1, le=1000)
    extraction_budget: int = Field(default=0, ge=0)
    session_extraction_limit: int = Field(default=0, ge=0)
    extraction_requests_per_minute: int = Field(default=2, ge=1)
    max_concurrent_extractions: int = Field(default=2, ge=1)
    app_name: str = "InvoiceGuard"
    database_url: str = Field(default=f"sqlite:///{(PROJECT_ROOT / 'invoiceguard.db').as_posix()}", repr=False)
    gemini_api_key: str = Field(default="", repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: int = Field(default=60, ge=1, le=300)
    gemini_max_attempts: int = Field(default=2, ge=1, le=2)
    max_upload_size_mb: int = Field(default=10, ge=1)
    allowed_origins: list[str] = Field(default_factory=list)

    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / ".env", extra="ignore",
                                      hide_input_in_errors=True)

    @model_validator(mode="after")
    def make_relative_sqlite_url_stable(self) -> Settings:
        for origin in self.allowed_origins:
            parsed = urlsplit(origin)
            if (parsed.scheme not in {"http", "https"} or not parsed.hostname or
                parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment or
                "*" in origin):
                raise ValueError("Allowed origins must be explicit HTTP(S) origins without paths.")
        prefix = "sqlite:///./"
        if self.database_url.startswith(prefix):
            relative = self.database_url[len(prefix):]
            self.database_url = f"sqlite:///{(PROJECT_ROOT / relative).as_posix()}"
        return self


settings = Settings()
