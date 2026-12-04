from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def normalize_db_url(url: str) -> str:
    """統一使用 psycopg 3 driver。"""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    domain: str = "localhost"
    app_env: str = "development"

    database_url: str

    google_client_id: str
    google_client_secret: str
    allowed_emails: Annotated[list[str], NoDecode] = []

    r2_account_id: str
    r2_access_key_id: str
    r2_secret_access_key: str
    r2_bucket: str
    upload_max_mb: int = 20

    @field_validator("allowed_emails", mode="before")
    @classmethod
    def _split_emails(cls, v):
        if isinstance(v, str):
            return [e.strip().lower() for e in v.split(",") if e.strip()]
        return v

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        return normalize_db_url(v)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def upload_max_bytes(self) -> int:
        return self.upload_max_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
