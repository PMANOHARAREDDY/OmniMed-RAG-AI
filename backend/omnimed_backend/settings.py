"""Django settings for OmniMed-RAG (env-driven, SQLite default, PostgreSQL ready)."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent

# Load .env without overriding explicit process environment variables (Docker/pytest).
load_dotenv(REPO_ROOT / ".env", override=False)
load_dotenv(BASE_DIR / ".env", override=False)

OMNIMED_ENV = os.getenv("OMNIMED_ENV", "development")
DEBUG = os.getenv("OMNIMED_DEBUG", "false").lower() in {"1", "true", "yes"}
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-ephemeral-key-change-in-env-for-production")

_allowed_hosts_raw = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,0.0.0.0,backend,testserver")
ALLOWED_HOSTS = [h.strip() for h in _allowed_hosts_raw.split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "api.apps.ApiConfig",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "api.middleware.SecurityAndRateLimitMiddleware",
]

ROOT_URLCONF = "omnimed_backend.urls"

# Match FastAPI routes without trailing slashes cleanly on POST/PUT/DELETE.
APPEND_SLASH = False

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "omnimed_backend.wsgi.application"
ASGI_APPLICATION = "omnimed_backend.asgi.application"


def _parse_database_url(db_url: str) -> dict:
    if db_url.startswith("sqlite:///"):
        raw_path = db_url[len("sqlite:///"):]
        db_path = Path(raw_path)
        if not db_path.is_absolute():
            db_path = (BASE_DIR / db_path).resolve()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(db_path),
        }

    normalized = db_url.replace("postgresql+psycopg://", "postgresql://", 1)
    if normalized.startswith("postgresql://") or normalized.startswith("postgres://"):
        parsed = urlparse(normalized)
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/") or "omnimed",
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
            "CONN_MAX_AGE": 60,
        }

    raise ValueError(f"Unsupported DATABASE_URL scheme: {db_url}")


DEFAULT_DB_URL = f"sqlite:///{(BASE_DIR / 'data' / 'omnimed.db').as_posix()}"
DATABASES = {
    "default": _parse_database_url(os.getenv("DATABASE_URL", DEFAULT_DB_URL)),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS settings matching frontend dev & Docker Nginx origins
_cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000")
CORS_ALLOWED_ORIGINS = [o.strip() for o in _cors_raw.split(",") if o.strip()]
CORS_ALLOW_CREDENTIALS = True

# Allow image uploads up to configured limit + small multipart overhead
MAX_IMAGE_SIZE_MB = int(os.getenv("MAX_IMAGE_SIZE_MB", "5"))
DATA_UPLOAD_MAX_MEMORY_SIZE = (MAX_IMAGE_SIZE_MB + 2) * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = (MAX_IMAGE_SIZE_MB + 2) * 1024 * 1024

# Match FastAPI X-Frame-Options: DENY
X_FRAME_OPTIONS = "DENY"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "api.auth.OmniMedJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "UNAUTHENTICATED_USER": None,
}
