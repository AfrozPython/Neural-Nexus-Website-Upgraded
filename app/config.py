"""Application configuration loaded from environment variables and optional .env file."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_file(env_path: Path) -> None:
    """Lightweight .env loader so the app works even without python-dotenv installed."""
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv_file(BASE_DIR / ".env")


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (BASE_DIR / p).resolve()


class Settings:
    """Centralized runtime settings."""

    APP_NAME: str = "Neural Nexus AI Institute"
    SECRET_KEY: str = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

    # One-time bootstrap credentials (never exposed to frontend templates or API responses)
    ADMIN_INITIAL_USERNAME: str = os.environ.get("ADMIN_INITIAL_USERNAME", "Admin")
    ADMIN_INITIAL_PASSWORD: str = os.environ.get("ADMIN_INITIAL_PASSWORD", "Afroz@123")

    # Session & lockout policies
    SESSION_COOKIE_NAME: str = "nnai_admin_session"
    SESSION_COOKIE_SECURE: bool = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in {"1", "true", "yes"}
    SESSION_TIMEOUT_MINUTES: int = int(os.environ.get("SESSION_TIMEOUT_MINUTES", "30"))
    MAX_LOGIN_ATTEMPTS: int = int(os.environ.get("MAX_LOGIN_ATTEMPTS", "5"))
    LOCKOUT_MINUTES: int = int(os.environ.get("LOCKOUT_MINUTES", "15"))

    # File upload limits
    MAX_PDF_SIZE_BYTES: int = int(os.environ.get("MAX_PDF_SIZE_MB", "25")) * 1024 * 1024
    MAX_IMAGE_SIZE_BYTES: int = int(os.environ.get("MAX_IMAGE_SIZE_MB", "5")) * 1024 * 1024
    ALLOWED_PDF_EXTENSIONS: frozenset[str] = frozenset({".pdf"})
    ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})

    # Duplicate enquiry cooldown in minutes
    ENQUIRY_DUPLICATE_WINDOW_MINUTES: int = int(os.environ.get("ENQUIRY_DUPLICATE_WINDOW_MINUTES", "10"))

    # Persistent storage directories
    DATABASE_PATH: Path = _resolve_path(os.environ.get("DATABASE_PATH", "data/neural_nexus.db"))
    MANUALS_STORAGE_DIR: Path = _resolve_path(os.environ.get("MANUALS_STORAGE_DIR", "storage/manuals"))
    COVERS_STORAGE_DIR: Path = _resolve_path(os.environ.get("COVERS_STORAGE_DIR", "storage/covers"))
    BACKUPS_STORAGE_DIR: Path = _resolve_path(os.environ.get("BACKUPS_STORAGE_DIR", "storage/backups"))
    SCHEMA_PATH: Path = BASE_DIR / "schema.sql"
    TEMPLATES_DIR: Path = BASE_DIR / "templates"
    STATIC_DIR: Path = BASE_DIR / "static"

    # Server
    HOST: str = os.environ.get("HOST", "0.0.0.0")
    PORT: int = int(os.environ.get("PORT", "8000"))

    def ensure_directories(self) -> None:
        self.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.MANUALS_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        self.COVERS_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        self.BACKUPS_STORAGE_DIR.mkdir(parents=True, exist_ok=True)


settings = Settings()
