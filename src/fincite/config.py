"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime configuration.

    Local and secret configuration lives in environment variables. Only
    non-secret defaults are committed to ``.env.example``.
    """

    app_env: str
    app_base_url: str
    company_code: str
    company_name: str
    report_years: tuple[int, ...]
    data_dir: Path
    mysql_host: str
    mysql_port: int
    mysql_user: str
    mysql_password: str
    mysql_database: str
    embedding_model: str
    model_dir: Path
    embedding_batch_size: int
    hybrid_alpha: float
    generation_backend: str
    rag_base_url: str
    rag_model: str
    api_token: str | None
    rate_limit_per_minute: int
    max_model_calls: int
    cors_origins: tuple[str, ...]

    @classmethod
    def from_env(cls) -> Settings:
        _load_dotenv(Path(".env"))
        years = tuple(
            sorted(
                {
                    int(part.strip())
                    for part in os.getenv("REPORT_YEARS", "2022,2023,2024,2025").split(",")
                    if part.strip()
                }
            )
        )
        if len(years) != 4:
            raise ValueError("REPORT_YEARS must contain four report years")

        return cls(
            app_env=os.getenv("APP_ENV", "local"),
            app_base_url=os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/"),
            company_code=os.getenv("COMPANY_CODE", "000333"),
            company_name=os.getenv("COMPANY_NAME", "美的集团"),
            report_years=years,
            data_dir=Path(os.getenv("DATA_DIR", "./data")),
            mysql_host=os.getenv("MYSQL_HOST", "127.0.0.1"),
            mysql_port=int(os.getenv("MYSQL_PORT", "3306")),
            mysql_user=os.getenv("MYSQL_USER", "root"),
            mysql_password=os.getenv("MYSQL_PASSWORD", ""),
            mysql_database=os.getenv("MYSQL_DATABASE", "fincite"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5"),
            model_dir=Path(os.getenv("MODEL_DIR", "./cache/models")),
            embedding_batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "32")),
            hybrid_alpha=float(os.getenv("HYBRID_ALPHA", "0.5")),
            generation_backend=os.getenv("GENERATION_BACKEND", "ollama"),
            rag_base_url=os.getenv("RAG_BASE_URL", "http://127.0.0.1:11434/v1"),
            rag_model=os.getenv("RAG_MODEL", "qwen3:4b"),
            api_token=os.getenv("RAG_API_TOKEN") or None,
            rate_limit_per_minute=int(os.getenv("RAG_RATE_LIMIT", "10")),
            max_model_calls=int(os.getenv("RAG_MAX_MODEL_CALLS", "3")),
            cors_origins=tuple(
                item.strip()
                for item in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
                if item.strip()
            ),
        )


def get_settings() -> Settings:
    """Return a fresh settings object for predictable tests."""

    return Settings.from_env()


def _load_dotenv(path: Path) -> None:
    """Load simple KEY=VALUE lines without overriding process variables."""

    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key:
            os.environ.setdefault(key, value)
