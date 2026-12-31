"""Centralised, environment-driven configuration for TRACORA.

Configuration objects are *instances* so that environment variables are read when
``create_app`` runs (after ``.env`` has been loaded) and not at import time.

Production configuration is validated strictly: the application refuses to start
with missing/weak secrets, wildcard CORS, the in-memory storage backend, etc.
"""
from __future__ import annotations

import base64
import os
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from cryptography.fernet import Fernet


class ConfigError(RuntimeError):
    """Raised when the configuration is invalid for the selected environment."""


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - configuration error path
        raise ConfigError(f"Environment variable {name} must be an integer.") from exc


def _list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def normalize_database_url(url: str) -> str:
    """Force the psycopg2 driver and the ``postgresql://`` scheme."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


class BaseConfig:
    ENV_NAME = "development"

    def __init__(self) -> None:
        self.DEBUG = False
        self.TESTING = False
        self.SECRET_KEY = os.getenv("SECRET_KEY", "")
        self.JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
        self.EPHEMERAL_SECRETS: list[str] = []
        if not self.SECRET_KEY:
            self.SECRET_KEY = secrets.token_urlsafe(48)
            self.EPHEMERAL_SECRETS.append("SECRET_KEY")
        if not self.JWT_SECRET_KEY:
            self.JWT_SECRET_KEY = secrets.token_urlsafe(48)
            self.EPHEMERAL_SECRETS.append("JWT_SECRET_KEY")
        self.RECOVERY_CODE_PEPPER = os.getenv("RECOVERY_CODE_PEPPER") or self.SECRET_KEY

        # --- Database
        self.SQLALCHEMY_DATABASE_URI = normalize_database_url(
            os.getenv("DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/tracora_dev")
        )
        self.SQLALCHEMY_TRACK_MODIFICATIONS = False
        self.SQLALCHEMY_ENGINE_OPTIONS = {
            "pool_pre_ping": True,
            "pool_size": _int("DB_POOL_SIZE", 10),
            "max_overflow": _int("DB_MAX_OVERFLOW", 10),
            "pool_recycle": 1800,
        }
        self.RLS_ENABLED = _bool("RLS_ENABLED", False)

        # --- JWT
        self.JWT_ALGORITHM = "HS256"
        self.JWT_DECODE_ALGORITHMS = ["HS256"]
        self.JWT_TOKEN_LOCATION = ["headers"]
        self.JWT_ERROR_MESSAGE_KEY = "message"
        self.JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=_int("JWT_ACCESS_MINUTES", 15))
        self.JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=_int("JWT_REFRESH_DAYS", 7))
        self.SESSION_ABSOLUTE_LIFETIME = timedelta(days=_int("SESSION_ABSOLUTE_DAYS", 30))

        # --- Password hashing (Argon2id, RFC 9106 "low memory" profile by default)
        self.ARGON2_TIME_COST = _int("ARGON2_TIME_COST", 3)
        self.ARGON2_MEMORY_COST_KIB = _int("ARGON2_MEMORY_COST_KIB", 65536)
        self.ARGON2_PARALLELISM = _int("ARGON2_PARALLELISM", 4)

        # --- Account security
        self.REGISTRATION_ENABLED = _bool("REGISTRATION_ENABLED", True)
        self.REQUIRE_ADMIN_ACTIVATION = _bool("REQUIRE_ADMIN_ACTIVATION", True)
        self.LOGIN_MAX_FAILURES = _int("LOGIN_MAX_FAILURES", 5)
        self.LOGIN_LOCK_MINUTES = _int("LOGIN_LOCK_MINUTES", 15)
        self.EMAIL_VERIFY_TTL_HOURS = _int("EMAIL_VERIFY_TTL_HOURS", 24)
        self.PASSWORD_RESET_TTL_MINUTES = _int("PASSWORD_RESET_TTL_MINUTES", 30)
        self.STEP_UP_WINDOW_SECONDS = _int("STEP_UP_WINDOW_SECONDS", 300)
        self.INVITATION_TTL_DAYS = _int("INVITATION_TTL_DAYS", 7)
        self.TRANSFER_TTL_DAYS = _int("TRANSFER_TTL_DAYS", 7)

        # --- MFA
        self.MFA_ISSUER = os.getenv("MFA_ISSUER", "TRACORA")
        self.MFA_TOTP_INTERVAL = 30
        self.MFA_TOTP_WINDOW = _int("MFA_TOTP_WINDOW", 1)
        self.MFA_MAX_FAILURES = _int("MFA_MAX_FAILURES", 5)
        self.MFA_LOCK_MINUTES = _int("MFA_LOCK_MINUTES", 15)
        self.MFA_CHALLENGE_TTL_SECONDS = _int("MFA_CHALLENGE_TTL_SECONDS", 300)
        self.MFA_RECOVERY_CODE_COUNT = _int("MFA_RECOVERY_CODE_COUNT", 10)
        self.MFA_ENCRYPTION_KEYS = os.getenv("MFA_ENCRYPTION_KEYS", "")

        # --- Audit signing (Ed25519). Format: "kid:base64(raw 32-byte private key),kid2:..."
        self.AUDIT_SIGNING_KEYS = os.getenv("AUDIT_SIGNING_KEYS", "")

        # --- Evidence / storage
        self.MAX_UPLOAD_BYTES = _int("MAX_UPLOAD_BYTES", 50 * 1024 * 1024)
        self.MAX_CONTENT_LENGTH = self.MAX_UPLOAD_BYTES + 1024 * 1024
        self.MAX_JSON_BYTES = _int("MAX_JSON_BYTES", 256 * 1024)
        self.STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "supabase")
        self.SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
        self.SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        self.SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "evidence-vault")
        self.STORAGE_TIMEOUT_SECONDS = _int("STORAGE_TIMEOUT_SECONDS", 60)
        self.SIGNED_URL_TTL_SECONDS = min(_int("SIGNED_URL_TTL_SECONDS", 120), 300)
        self.ORPHAN_GRACE_MINUTES = _int("ORPHAN_GRACE_MINUTES", 30)
        # none | builtin (EICAR only, for dev/test) | clamav
        self.MALWARE_SCAN_MODE = os.getenv("MALWARE_SCAN_MODE", "none")
        self.CLAMAV_HOST = os.getenv("CLAMAV_HOST", "127.0.0.1")
        self.CLAMAV_PORT = _int("CLAMAV_PORT", 3310)
        self.MALWARE_SCAN_FAIL_CLOSED = _bool("MALWARE_SCAN_FAIL_CLOSED", True)

        # --- HTTP / API
        self.CORS_ORIGINS = _list("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
        self.FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000").rstrip("/")
        self.TRUSTED_PROXY_COUNT = _int("TRUSTED_PROXY_COUNT", 0)
        self.RATELIMIT_ENABLED = _bool("RATELIMIT_ENABLED", True)
        self.RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
        self.RATELIMIT_HEADERS_ENABLED = True
        self.RATELIMIT_DEFAULT = os.getenv("RATELIMIT_DEFAULT", "300 per minute")
        self.HSTS_ENABLED = _bool("HSTS_ENABLED", False)
        self.JSON_SORT_KEYS = False

        # --- Email
        self.EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "console")  # console|smtp|memory
        self.EMAIL_FROM = os.getenv("EMAIL_FROM", "no-reply@tracora.local")
        self.SMTP_HOST = os.getenv("SMTP_HOST", "")
        self.SMTP_PORT = _int("SMTP_PORT", 587)
        self.SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
        self.SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
        self.SMTP_STARTTLS = _bool("SMTP_STARTTLS", True)

        # --- Logging
        self.LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
        self.LOG_JSON = _bool("LOG_JSON", True)

        self._apply_ephemeral_crypto_defaults()

    # ------------------------------------------------------------------ helpers
    def _apply_ephemeral_crypto_defaults(self) -> None:
        """Development/test convenience: generate throw-away crypto keys."""
        if self.ENV_NAME == "production":
            return
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        if not self.MFA_ENCRYPTION_KEYS:
            self.MFA_ENCRYPTION_KEYS = "dev1:" + Fernet.generate_key().decode()
            self.EPHEMERAL_SECRETS.append("MFA_ENCRYPTION_KEYS")
        if not self.AUDIT_SIGNING_KEYS:
            raw = Ed25519PrivateKey.generate().private_bytes(
                serialization.Encoding.Raw,
                serialization.PrivateFormat.Raw,
                serialization.NoEncryption(),
            )
            self.AUDIT_SIGNING_KEYS = "dev1:" + base64.b64encode(raw).decode()
            self.EPHEMERAL_SECRETS.append("AUDIT_SIGNING_KEYS")

    def validate(self) -> None:
        """Hook for environment specific validation."""


class DevelopmentConfig(BaseConfig):
    ENV_NAME = "development"

    def __init__(self) -> None:
        super().__init__()
        self.DEBUG = _bool("FLASK_DEBUG", False)
        self.LOG_JSON = _bool("LOG_JSON", False)
        if self.STORAGE_BACKEND == "supabase" and not (self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY):
            # Allow local development without Supabase credentials.
            self.STORAGE_BACKEND = "memory"
        self.MALWARE_SCAN_MODE = os.getenv("MALWARE_SCAN_MODE", "builtin")
        self.EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "console")


class TestingConfig(BaseConfig):
    ENV_NAME = "testing"

    def __init__(self) -> None:
        super().__init__()
        url = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:5432/tracora_test")
        db_name = urlparse(url).path.lstrip("/")
        if not db_name.endswith("_test"):
            raise ConfigError(
                "Refusing to run tests: the TEST_DATABASE_URL database name must end with '_test' "
                f"(got '{db_name}')."
            )
        self.SQLALCHEMY_DATABASE_URI = normalize_database_url(url)
        self.TESTING = True
        self.RATELIMIT_ENABLED = _bool("TEST_RATELIMIT_ENABLED", False)  # a dedicated test enables it
        self.STORAGE_BACKEND = "memory"
        self.EMAIL_BACKEND = "memory"
        self.MALWARE_SCAN_MODE = "builtin"
        self.REQUIRE_ADMIN_ACTIVATION = False
        self.ARGON2_TIME_COST = 1
        self.ARGON2_MEMORY_COST_KIB = 8192
        self.ARGON2_PARALLELISM = 1
        self.LOG_JSON = False
        self.LOG_LEVEL = "WARNING"
        self.SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20}
        self.MAX_UPLOAD_BYTES = 2 * 1024 * 1024
        self.MAX_CONTENT_LENGTH = self.MAX_UPLOAD_BYTES + 1024 * 1024


class ProductionConfig(BaseConfig):
    ENV_NAME = "production"

    def __init__(self) -> None:
        super().__init__()
        self.HSTS_ENABLED = _bool("HSTS_ENABLED", True)
        self.EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "smtp")

    def validate(self) -> None:
        problems: list[str] = []
        database_url = os.getenv("DATABASE_URL", "")
        if not database_url:
            problems.append("DATABASE_URL must be set.")
        else:
            parsed = urlparse(database_url)
            if parsed.scheme not in ("postgresql", "postgresql+psycopg2", "postgres"):
                problems.append("DATABASE_URL must point to PostgreSQL.")
            if parsed.hostname in ("127.0.0.1", "localhost", "::1"):
                problems.append("Production DATABASE_URL must not use a local PostgreSQL host.")
        for name in ("SECRET_KEY", "JWT_SECRET_KEY"):
            value = getattr(self, name)
            if name in self.EPHEMERAL_SECRETS or len(value) < 32:
                problems.append(f"{name} must be set to a random value of at least 32 characters.")
        if self.SECRET_KEY == self.JWT_SECRET_KEY:
            problems.append("SECRET_KEY and JWT_SECRET_KEY must be different.")
        if not os.getenv("DATABASE_URL"):
            problems.append("DATABASE_URL must be set.")
        if not self.MFA_ENCRYPTION_KEYS:
            problems.append("MFA_ENCRYPTION_KEYS must be set (use scripts/generate_keys.py).")
        else:
            try:
                for spec in _list_specs(self.MFA_ENCRYPTION_KEYS):
                    Fernet(spec[1].encode())
            except Exception:  # noqa: BLE001 - any parsing failure is a config error
                problems.append("MFA_ENCRYPTION_KEYS contains an invalid 'kid:fernet-key' entry.")
        if not self.AUDIT_SIGNING_KEYS:
            problems.append("AUDIT_SIGNING_KEYS must be set (use scripts/generate_keys.py).")
        if self.STORAGE_BACKEND != "supabase":
            problems.append("STORAGE_BACKEND must be 'supabase' in production.")
        elif not (self.SUPABASE_URL.startswith("https://") and self.SUPABASE_SERVICE_ROLE_KEY):
            problems.append("SUPABASE_URL (https) and SUPABASE_SERVICE_ROLE_KEY must be set.")
        if not self.CORS_ORIGINS or "*" in self.CORS_ORIGINS:
            problems.append("CORS_ORIGINS must list explicit origins (no wildcard).")
        else:
            for origin in self.CORS_ORIGINS:
                if not origin.startswith("https://"):
                    problems.append("CORS_ORIGINS must contain only HTTPS origins in production.")
        frontend_url = os.getenv("FRONTEND_URL", "").rstrip("/")
        if not frontend_url:
            problems.append("FRONTEND_URL must be set.")
        elif not frontend_url.startswith("https://"):
            problems.append("FRONTEND_URL must use HTTPS in production.")
        elif frontend_url not in self.CORS_ORIGINS:
            problems.append("FRONTEND_URL must be included in CORS_ORIGINS.")
        if self.EMAIL_BACKEND == "memory":
            problems.append("EMAIL_BACKEND 'memory' is not allowed in production.")
        if self.EMAIL_BACKEND == "smtp" and not self.SMTP_HOST:
            problems.append("SMTP_HOST must be set when EMAIL_BACKEND=smtp.")
        if self.MALWARE_SCAN_MODE not in {"none", "clamav"}:
            problems.append("MALWARE_SCAN_MODE must be 'clamav' or 'none' in production.")
        if self.ARGON2_MEMORY_COST_KIB < 19456 or self.ARGON2_TIME_COST < 2:
            problems.append("Argon2 parameters are below the OWASP minimum (m>=19 MiB, t>=2).")
        if problems:
            raise ConfigError("Invalid production configuration:\n - " + "\n - ".join(problems))


def _list_specs(raw: str) -> list[tuple[str, str]]:
    specs = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        kid, _, key = item.partition(":")
        if not kid or not key:
            raise ConfigError("Key specs must look like 'kid:key'.")
        specs.append((kid, key))
    return specs


def get_config(name: str | None = None) -> BaseConfig:
    name = (name or os.getenv("TRACORA_ENV") or os.getenv("FLASK_ENV") or "development").lower()
    mapping = {
        "development": DevelopmentConfig,
        "dev": DevelopmentConfig,
        "testing": TestingConfig,
        "test": TestingConfig,
        "production": ProductionConfig,
        "prod": ProductionConfig,
    }
    if name not in mapping:
        raise ConfigError(f"Unknown environment '{name}'.")
    cfg = mapping[name]()
    cfg.validate()
    return cfg
