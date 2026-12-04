"""Configuration centralisée, pilotée par variables d'environnement."""
import os
import secrets


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    ENV = os.getenv("ENV", "production")
    VERSION = "3.1.0"

    # Uploads
    MAX_FILE_MB = _int("MAX_FILE_MB", 50)          # taille max par fichier
    MAX_REQUEST_MB = _int("MAX_REQUEST_MB", 120)   # taille max d'une requête
    MAX_FILES = _int("MAX_FILES", 20)

    # Rate limiting (par IP)
    RATE_LIMIT_ENABLED = _bool("RATE_LIMIT_ENABLED", True)
    RATE_POST_PER_MIN = _int("RATE_POST_PER_MIN", 20)    # traitements lourds
    RATE_GET_PER_MIN = _int("RATE_GET_PER_MIN", 240)     # navigation / polling
    RATE_PER_HOUR = _int("RATE_PER_HOUR", 400)
    TRUST_PROXY = _bool("TRUST_PROXY", True)             # lit X-Forwarded-For (Render)

    # CORS : "*" par défaut (app desktop), à restreindre en prod
    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]

    # Admin
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")     # vide => admin désactivé
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)
    ADMIN_TOKEN_TTL = _int("ADMIN_TOKEN_TTL", 3600)

    # IA
    DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_URL = os.getenv("DEEPSEEK_URL", "https://api.deepseek.com/chat/completions")
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

    # Divers
    JOB_CONCURRENCY = _int("JOB_CONCURRENCY", 1)
    JOB_TTL_SECONDS = _int("JOB_TTL_SECONDS", 900)
    DOCS_ENABLED = _bool("DOCS_ENABLED", False)

    @property
    def max_file_bytes(self) -> int:
        return self.MAX_FILE_MB * 1024 * 1024

    @property
    def max_request_bytes(self) -> int:
        return self.MAX_REQUEST_MB * 1024 * 1024


settings = Settings()
