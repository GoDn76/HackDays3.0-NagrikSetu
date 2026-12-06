"""Application configuration classes with fail-fast env validation."""

import os


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


class BaseConfig:
    """Shared base configuration."""

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JSON_SORT_KEYS = False

    JWT_EXPIRES_MINUTES = int(os.environ.get("JWT_EXPIRES_MINUTES", "10080"))
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip()
    GEMINI_TIMEOUT_SECONDS = int(os.environ.get("GEMINI_TIMEOUT_SECONDS", "15"))

    RATE_LIMIT_DEFAULT = os.environ.get("RATE_LIMIT_DEFAULT", "200 per hour")
    RATE_LIMIT_AUTH = os.environ.get("RATE_LIMIT_AUTH", "10 per minute")
    RATE_LIMIT_AI = os.environ.get("RATE_LIMIT_AI", "20 per minute")

    MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", "uploads")
    CLOUDINARY_URL = os.environ.get("CLOUDINARY_URL", "").strip()
    CLOUDINARY_CLOUD_NAME = os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip()
    CLOUDINARY_API_KEY = os.environ.get("CLOUDINARY_API_KEY", "").strip()
    CLOUDINARY_API_SECRET = os.environ.get("CLOUDINARY_API_SECRET", "").strip()

    RATELIMIT_HEADERS_ENABLED = True

    @classmethod
    def init_from_env(cls) -> None:
        """Validate required secrets and connection strings at startup."""
        db_url = _require_env("DATABASE_URL")
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif db_url.startswith("postgresql://"):
            db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
        cls.SQLALCHEMY_DATABASE_URI = db_url
        cls.JWT_SECRET = _require_env("JWT_SECRET")
        if len(cls.JWT_SECRET) < 16:
            raise RuntimeError("JWT_SECRET must be at least 16 characters long")
        raw_origin = _require_env("CLIENT_ORIGIN")
        cls.CLIENT_ORIGINS = _parse_origins(raw_origin)


class DevelopmentConfig(BaseConfig):
    """Development configuration."""

    DEBUG = True


class ProductionConfig(BaseConfig):
    """Production configuration."""

    DEBUG = False


class TestingConfig(BaseConfig):
    """Testing configuration (used by pytest)."""

    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite:///:memory:")
    JWT_SECRET = os.environ.get("JWT_SECRET", "test-only-jwt-secret-key-min-32-chars")
    CLIENT_ORIGINS = ["http://localhost:5173"]
    RATELIMIT_ENABLED = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config(env_name: str | None = None) -> type[BaseConfig]:
    """Return the config class for the given environment name."""
    selected = (env_name or os.environ.get("FLASK_ENV") or "development").lower().strip()
    cfg = CONFIG_MAP.get(selected, DevelopmentConfig)
    if cfg is not TestingConfig:
        cfg.init_from_env()
    return cfg
