import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment configuration. There are no secret keys in this demo."""

    model_config = SettingsConfigDict(
        env_prefix="SAATHNOTE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = (
        "sqlite:////tmp/saathnote.db" if os.environ.get("VERCEL") else "sqlite:///./data/saathnote.db"
    )
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    demo_reset_enabled: bool = False
    log_level: str = "INFO"
    max_transcript_chars: int = 4000
    max_correction_chars: int = 1000
    max_question_chars: int = 500
    max_clarification_chars: int = 1000
    max_body_bytes: int = 65536
    host: str = "0.0.0.0"
    port: int = 8077
    serve_ui: bool = False
    app_name: str = "CareCue"

    def origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
