"""Application configuration loaded from environment variables."""
from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Insight360 — Enterprise Intelligence Platform"
    app_version: str = "1.0.0"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    insight360_db_path: str = str(BACKEND_DIR / "data" / "insight360.db")
    insight360_max_upload_mb: int = 25
    insight360_cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    sample_data_dir: str = str(PROJECT_ROOT / "sample_data")

    @property
    def db_path(self) -> Path:
        p = Path(self.insight360_db_path)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def sample_dir(self) -> Path:
        p = Path(self.sample_data_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.insight360_cors_origins.split(",") if o.strip()]

    @property
    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())


settings = Settings()
