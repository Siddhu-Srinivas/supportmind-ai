"""Application settings and structured logging configuration."""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DOCS_DIR = ROOT_DIR / "docs"
FRONTEND_DIR = ROOT_DIR / "frontend"

load_dotenv(ROOT_DIR / ".env")

GLOBAL_SOLUTIONS_BANK_ID = "supportmind-global-solutions"


def customer_bank_id(customer_id: str) -> str:
    """Return the canonical Hindsight memory bank ID for a customer.

    Args:
        customer_id: Validated customer identifier.

    Returns:
        Scoped memory bank identifier.
    """
    clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", customer_id.strip())
    if not clean_id:
        raise ValueError("Invalid customer_id")
    return f"supportmind-{clean_id}"


def mask_secret(value: str | None) -> str:
    """Mask an API key or secret so it is never exposed in logs."""
    if not value:
        return "<unset>"
    if len(value) <= 8:
        return "***"
    return f"{value[:4]}...{value[-4:]}"


class SecretRedactingFilter(logging.Filter):
    """Logging filter that redacts configured secrets from log records."""

    def __init__(self, secrets: list[str]) -> None:
        super().__init__()
        self._secrets = [s for s in secrets if s and len(s) > 6 and "your_" not in s]

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for secret in self._secrets:
            if secret in msg:
                msg = msg.replace(secret, mask_secret(secret))
        record.msg = msg
        record.args = ()
        return True


INSECURE_SESSION_SECRETS = frozenset(
    {
        "",
        "secret",
        "default",
        "changeme",
        "change-me",
        "your_session_secret_here",
        "supportmind-local-dev-secret",
    }
)


@dataclass(frozen=True)
class Settings:
    """Runtime configuration loaded from environment variables."""

    hindsight_api_key: str = field(
        default_factory=lambda: os.getenv("HINDSIGHT_API_KEY", "").strip()
    )
    hindsight_base_url: str = field(
        default_factory=lambda: os.getenv(
            "HINDSIGHT_BASE_URL", "https://api.hindsight.vectorize.io"
        ).strip()
    )
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip())
    groq_primary_model: str = field(
        default_factory=lambda: os.getenv("GROQ_PRIMARY_MODEL", "openai/gpt-oss-120b").strip()
    )
    groq_fallback_model: str = field(
        default_factory=lambda: os.getenv("GROQ_FALLBACK_MODEL", "qwen/qwen3-32b").strip()
    )
    session_secret: str = field(default_factory=lambda: os.getenv("SESSION_SECRET", "").strip())
    session_ttl_seconds: int = field(
        default_factory=lambda: int(os.getenv("SESSION_TTL_SECONDS", "3600"))
    )
    tickets_db_path: str = field(
        default_factory=lambda: os.getenv(
            "TICKETS_DB_PATH", str(DATA_DIR / "supportmind_tickets.db")
        ).strip()
    )
    allow_local_memory_fallback: bool = field(
        default_factory=lambda: os.getenv("ALLOW_LOCAL_MEMORY_FALLBACK", "false").strip().lower()
        in {"1", "true", "yes"}
    )
    demo_mode: bool = field(
        default_factory=lambda: os.getenv(
            "DEMO_MODE",
            "false" if os.getenv("APP_ENV", "development").strip().lower() in {"production", "prod"} else "true",
        )
        .strip()
        .lower()
        in {"1", "true", "yes"}
    )
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development").strip())
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").strip())
    hindsight_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("HINDSIGHT_TIMEOUT_SECONDS", "15.0"))
    )
    rate_limit_per_minute: int = field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            ).split(",")
            if o.strip()
        ]
    )

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"} or bool(os.getenv("VERCEL"))

    @property
    def has_hindsight_credentials(self) -> bool:
        return bool(
            self.hindsight_api_key
            and self.hindsight_api_key != "your_hindsight_api_key_here"
        )

    @property
    def has_groq_credentials(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key != "your_groq_api_key_here")

    @property
    def has_valid_session_secret(self) -> bool:
        secret = self.session_secret
        if not secret or secret.lower() in INSECURE_SESSION_SECRETS:
            return False
        if len(secret) < 32:
            return False
        if secret == self.hindsight_api_key or secret == self.groq_api_key:
            return False
        return True

    def validate_security(self) -> None:
        """Fail fast on insecure secret or persistence configuration in production."""
        if self.session_ttl_seconds <= 0:
            raise RuntimeError("SESSION_TTL_SECONDS must be a positive integer.")
        if self.session_secret and (
            self.session_secret == self.hindsight_api_key
            or self.session_secret == self.groq_api_key
        ):
            raise RuntimeError(
                "SESSION_SECRET must be a dedicated secret and must not reuse API keys."
            )
        if self.is_production:
            if not self.has_valid_session_secret:
                raise RuntimeError(
                    "Production startup blocked: SESSION_SECRET must be set to a dedicated "
                    "non-default random value of at least 32 characters."
                )
            if not self.has_hindsight_credentials and not self.allow_local_memory_fallback:
                raise RuntimeError(
                    "Production startup blocked: HINDSIGHT_API_KEY is required for durable "
                    "memory persistence (local JSON fallback is disabled in production)."
                )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()


def configure_logging(level: str = "INFO") -> None:
    """Configure structured logging with secret redaction."""
    settings = get_settings()
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=getattr(logging, level.upper(), logging.INFO),
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )
    else:
        root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    redactor = SecretRedactingFilter(
        [settings.hindsight_api_key, settings.groq_api_key, settings.session_secret]
    )
    for handler in root_logger.handlers:
        handler.addFilter(redactor)
