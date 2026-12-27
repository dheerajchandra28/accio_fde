from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite+pysqlite:///./dev.db"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: str = ""
    enable_eval_hooks: bool = True
    ops_password: str = "changeme-ops-password"
    opt_out_pepper: str = "dev-opt-out-pepper"
    reminder_after_minutes: int = 60
    ops_handoff_after_minutes: int = 120
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
