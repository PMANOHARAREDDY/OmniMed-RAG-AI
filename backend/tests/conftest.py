"""Pytest configuration for OmniMed-RAG Django backend using isolated temp SQLite DB & uploads."""
from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

_TEST_TMP_DIR = Path(tempfile.mkdtemp(prefix="omnimed_django_test_"))
_TEST_DB_FILE = _TEST_TMP_DIR / "test_omnimed.db"
_TEST_UPLOAD_DIR = _TEST_TMP_DIR / "uploads"
_TEST_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _cleanup_tmp() -> None:
    try:
        from django.db import connections

        connections.close_all()
    except Exception:
        pass
    shutil.rmtree(_TEST_TMP_DIR, ignore_errors=True)


atexit.register(_cleanup_tmp)


def pytest_configure(config) -> None:
    os.environ["DJANGO_SETTINGS_MODULE"] = "omnimed_backend.settings"
    os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"
    os.environ["UPLOAD_DIR"] = str(_TEST_UPLOAD_DIR)
    os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "1000"
    os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-123456"
    # Isolate tests from developer's real .env LLM keys & live web calls (fast, deterministic)
    os.environ["LLM_PROVIDER"] = "local_grounded"
    os.environ["ENABLE_LIVE_WEB_SOURCES"] = "false"
    for key_var in (
        "LLM_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "DEEPSEEK_API_KEY",
    ):
        os.environ[key_var] = ""

    import django

    django.setup()
    from api.config import get_settings

    get_settings.cache_clear()
    from api.security import rate_limiter

    rate_limiter.max_requests = 1000
    rate_limiter.reset()


class DjangoAPITestClient:
    """Thin convenience adapter over DRF APIClient supporting FastAPI-style kwargs."""

    def __init__(self):
        from rest_framework.test import APIClient

        self._client = APIClient()

    @staticmethod
    def _extra_headers(headers: dict | None) -> dict:
        extra = {}
        for k, v in (headers or {}).items():
            key = "HTTP_" + k.upper().replace("-", "_")
            extra[key] = v
        return extra

    def get(self, url: str, headers: dict | None = None, **kwargs):
        return self._client.get(url, **self._extra_headers(headers), **kwargs)

    def post(
        self,
        url: str,
        json: dict | None = None,
        data: dict | None = None,
        files: dict | None = None,
        headers: dict | None = None,
    ):
        extra = self._extra_headers(headers)
        if files is not None:
            from django.core.files.uploadedfile import SimpleUploadedFile

            payload = dict(data or {})
            for field_name, file_spec in files.items():
                filename, content, content_type = file_spec
                payload[field_name] = SimpleUploadedFile(
                    filename, content, content_type=content_type
                )
            return self._client.post(url, data=payload, format="multipart", **extra)
        return self._client.post(url, data=json or data or {}, format="json", **extra)

    def put(self, url: str, json: dict | None = None, headers: dict | None = None):
        return self._client.put(
            url, data=json or {}, format="json", **self._extra_headers(headers)
        )

    def delete(self, url: str, headers: dict | None = None):
        return self._client.delete(url, **self._extra_headers(headers))


@pytest.fixture(scope="session")
def test_client():
    from django.core.management import call_command

    call_command("migrate", verbosity=0, interactive=False)
    yield DjangoAPITestClient()
