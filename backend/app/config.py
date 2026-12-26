"""Application configuration loaded from environment variables."""

from functools import lru_cache
import os
from pathlib import Path
import secrets
import warnings

from dotenv import load_dotenv
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Load root .env first, then allow backend/.env to override local backend settings.
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env", override=True)

DEFAULT_SQLITE_PATH = BACKEND_DIR / "twiggy.db"
_PLACEHOLDER_SECRETS = {
    "",
    "replace-with-a-strong-random-secret",
    "your-strong-random-jwt-secret",
    "changeme",
    "secret",
}
_EPHEMERAL_DEV_SECRET: str | None = None


def _normalize_database_url(raw_url: str | None) -> str:
    """Normalize database URL for SQLite (local dev) or PostgreSQL + psycopg3 (production)."""
    if not raw_url or not raw_url.strip():
        return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"

    url = raw_url.strip()
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


DEFAULT_DEPLOYED_ORIGINS: tuple[str, ...] = (
    "https://twiggy-genie-sooty-gamma.vercel.app",
    "https://twiggy-genie-76tetnuvk-dev-9aca.vercel.app",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


def _parse_allowed_origins(frontend_url: str) -> list[str]:
    """Build explicit CORS allow-list preserving FRONTEND_URL first (never wildcard with creds)."""
    origins: list[str] = []
    for item in frontend_url.split(","):
        origin = item.strip().rstrip("/")
        if origin and origin not in origins:
            origins.append(origin)
    for fallback in DEFAULT_DEPLOYED_ORIGINS:
        if fallback not in origins and "*" not in origins:
            origins.append(fallback)
    return origins or list(DEFAULT_DEPLOYED_ORIGINS)


def _resolve_jwt_secret(raw_secret: str | None, environment: str) -> str:
    """Resolve JWT secret without hardcoding secrets in source code."""
    global _EPHEMERAL_DEV_SECRET

    candidate = (raw_secret or "").strip()
    if candidate and candidate not in _PLACEHOLDER_SECRETS:
        return candidate

    if environment.lower() == "production":
        raise RuntimeError(
            "JWT_SECRET must be set to a strong random value in production."
        )

    if _EPHEMERAL_DEV_SECRET is None:
        _EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)
        warnings.warn(
            "JWT_SECRET is unset or placeholder; using an ephemeral secret for this "
            "process. Set JWT_SECRET in .env for persistent sessions.",
            RuntimeWarning,
            stacklevel=2,
        )
    return _EPHEMERAL_DEV_SECRET


def _parse_bool(raw_value: str | None, default: bool) -> bool:
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    """Typed application settings derived from environment variables."""

    app_name: str = "Twiggy API"
    app_version: str = "0.2.0"
    environment: str = Field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    database_url: str = Field(
        default_factory=lambda: _normalize_database_url(os.getenv("DATABASE_URL"))
    )
    jwt_secret: str = Field(default_factory=lambda: os.getenv("JWT_SECRET", ""))
    jwt_algorithm: str = Field(default_factory=lambda: os.getenv("JWT_ALGORITHM", "HS256"))
    jwt_expire_minutes: int = Field(
        default_factory=lambda: int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    )
    eval_token_expire_minutes: int = Field(
        default_factory=lambda: int(os.getenv("EVAL_TOKEN_EXPIRE_MINUTES", "120"))
    )
    delivery_fee: float = Field(
        default_factory=lambda: float(os.getenv("DELIVERY_FEE", "30.0"))
    )
    order_confirmation_ttl_minutes: int = Field(
        default_factory=lambda: int(os.getenv("ORDER_CONFIRMATION_TTL_MINUTES", "5"))
    )
    high_value_order_threshold: float = Field(
        default_factory=lambda: float(os.getenv("HIGH_VALUE_ORDER_THRESHOLD", "2000.0"))
    )
    rate_limit_enabled: bool = Field(
        default_factory=lambda: _parse_bool(os.getenv("RATE_LIMIT_ENABLED"), True)
    )
    llm_provider: str = Field(
        default_factory=lambda: os.getenv("LLM_PROVIDER", "auto").strip().lower()
    )
    groq_model: str = Field(
        default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    )
    gemini_model: str = Field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    )
    order_simulator_enabled: bool = Field(
        default_factory=lambda: _parse_bool(os.getenv("ORDER_SIMULATOR_ENABLED"), True)
    )
    auto_import_dataset: bool = Field(
        default_factory=lambda: _parse_bool(os.getenv("AUTO_IMPORT_DATASET"), True)
    )
    order_lifecycle_interval_seconds: float = Field(
        default_factory=lambda: float(os.getenv("ORDER_LIFECYCLE_INTERVAL_SECONDS", "30.0"))
    )
    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    groq_api_key: str = Field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    frontend_url: str = Field(
        default_factory=lambda: os.getenv("FRONTEND_URL", "http://localhost:3000")
    )
    mcp_allowed_hosts: str = Field(
        default_factory=lambda: os.getenv("MCP_ALLOWED_HOSTS", "")
    )
    render_external_hostname: str = Field(
        default_factory=lambda: os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
    )
    public_base_url: str = Field(
        default_factory=lambda: os.getenv("PUBLIC_BASE_URL", "")
    )
    google_client_id: str = Field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_ID", ""))
    google_client_secret: str = Field(default_factory=lambda: os.getenv("GOOGLE_CLIENT_SECRET", ""))
    google_redirect_uri: str = Field(default_factory=lambda: os.getenv("GOOGLE_REDIRECT_URI", ""))
    microsoft_client_id: str = Field(default_factory=lambda: os.getenv("MICROSOFT_CLIENT_ID", ""))
    microsoft_client_secret: str = Field(default_factory=lambda: os.getenv("MICROSOFT_CLIENT_SECRET", ""))
    microsoft_tenant_id: str = Field(default_factory=lambda: os.getenv("MICROSOFT_TENANT_ID", "common"))
    microsoft_redirect_uri: str = Field(default_factory=lambda: os.getenv("MICROSOFT_REDIRECT_URI", ""))
    smtp_host: str = Field(default_factory=lambda: os.getenv("SMTP_HOST", ""))
    smtp_port: int = Field(default_factory=lambda: int(os.getenv("SMTP_PORT", "587")))
    smtp_username: str = Field(default_factory=lambda: os.getenv("SMTP_USERNAME", ""))
    smtp_password: str = Field(default_factory=lambda: os.getenv("SMTP_PASSWORD", ""))
    email_from: str = Field(default_factory=lambda: os.getenv("EMAIL_FROM", ""))
    password_reset_ttl_minutes: int = Field(
        default_factory=lambda: max(15, min(30, int(os.getenv("PASSWORD_RESET_TTL_MINUTES", "20"))))
    )

    @property
    def effective_jwt_secret(self) -> str:
        return _resolve_jwt_secret(self.jwt_secret, self.environment)

    @property
    def allowed_origins(self) -> list[str]:
        return _parse_allowed_origins(self.frontend_url)

    @property
    def database_dialect(self) -> str:
        return self.database_url.split(":", 1)[0].split("+", 1)[0]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
