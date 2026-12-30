"""Security, password hashing, JWT helpers, rate limiting, PII redaction, and upload validation (Django/DRF)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Deque

import jwt
from PIL import Image, UnidentifiedImageError
from rest_framework import status
from rest_framework.exceptions import APIException, AuthenticationFailed

from api.config import get_settings

# PBKDF2 password hashing (stdlib — zero native build issues, OWASP recommended iterations)
PBKDF2_ITERATIONS = 260_000


class HttpAPIError(APIException):
    def __init__(self, detail: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        self.status_code = status_code
        super().__init__(detail=detail)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_s, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_s)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(computed, expected)
    except Exception:
        return False


def create_access_token(user_id: str, role: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise AuthenticationFailed("Invalid or expired authentication token.") from exc


# Sliding-window in-memory rate limiter (swap for Redis in multi-worker production)
class InMemoryRateLimiter:
    def __init__(self, max_requests_per_minute: int = 120):
        self.max_requests = max_requests_per_minute
        self.window_seconds = 60.0
        self._hits: dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = time.monotonic()
        dq = self._hits[key]
        while dq and now - dq[0] > self.window_seconds:
            dq.popleft()
        if len(dq) >= self.max_requests:
            return False
        dq.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = InMemoryRateLimiter(get_settings().rate_limit_requests_per_minute)


def client_ip(request) -> str:
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR") or "unknown"


# Sensitive-data redaction for audit logs
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{3}[\s.-]?\d{4}\b")
_SECRET_RE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|bearer\s+[A-Za-z0-9._-]{12,}|api[_-]?key\s*[:=]\s*\S+)\b", re.IGNORECASE)
_ID_NUM_RE = re.compile(r"\b\d{10,16}\b")


def sanitize_for_audit(text: str, max_len: int = 240) -> str:
    redacted = _EMAIL_RE.sub("[EMAIL_REDACTED]", text)
    redacted = _PHONE_RE.sub("[PHONE_REDACTED]", redacted)
    redacted = _SECRET_RE.sub("[SECRET_REDACTED]", redacted)
    redacted = _ID_NUM_RE.sub("[ID_REDACTED]", redacted)
    redacted = " ".join(redacted.split())
    if len(redacted) > max_len:
        return redacted[: max_len - 3] + "..."
    return redacted


# Magic-byte + MIME + Pillow verification for image uploads
_EXT_BY_FORMAT = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
_MIME_BY_FORMAT = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


def validate_and_save_image(raw_bytes: bytes, declared_mime: str | None, upload_dir: str) -> tuple[str, str, int]:
    settings = get_settings()
    if not raw_bytes:
        raise HttpAPIError("Uploaded image file is empty.", status_code=status.HTTP_400_BAD_REQUEST)
    if len(raw_bytes) > settings.max_image_bytes:
        raise HttpAPIError(
            f"Image exceeds maximum allowed size of {settings.max_image_size_mb} MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    declared = (declared_mime or "").lower().split(";")[0].strip()
    if declared and declared not in settings.allowed_mime_list:
        raise HttpAPIError(
            f"Unsupported image format '{declared}'. Allowed formats: JPEG, PNG, WebP.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    # Verify actual image signature & re-encode cleanly to strip EXIF metadata & embedded payloads
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            if img_format not in _EXT_BY_FORMAT:
                raise HttpAPIError(
                    "Unsupported or invalid image content. Only JPEG, PNG, and WebP images are accepted.",
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                )
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img2:
            if img_format == "JPEG" and img2.mode not in ("RGB", "L"):
                img2 = img2.convert("RGB")
            out_buf = io.BytesIO()
            save_kwargs = {"quality": 90} if img_format == "JPEG" else {}
            img2.save(out_buf, format=img_format, **save_kwargs)
            clean_bytes = out_buf.getvalue()
    except HttpAPIError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise HttpAPIError(
            "File content is not a valid JPEG, PNG, or WebP image.",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        ) from exc

    target_dir = Path(upload_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    secure_name = f"{uuid.uuid4().hex}{_EXT_BY_FORMAT[img_format]}"
    dest_path = (target_dir / secure_name).resolve()

    # Defense-in-depth path traversal guard
    if target_dir not in dest_path.parents:
        raise HttpAPIError("Invalid upload destination path.", status_code=status.HTTP_400_BAD_REQUEST)

    dest_path.write_bytes(clean_bytes)
    return str(dest_path), _MIME_BY_FORMAT[img_format], len(clean_bytes)


def secure_delete_file(file_path: str | None) -> bool:
    if not file_path:
        return False
    try:
        p = Path(file_path)
        if p.exists() and p.is_file():
            # Overwrite small/medium transient images with zeros before unlinking
            size = p.stat().st_size
            if size <= 10 * 1024 * 1024:
                p.write_bytes(b"\x00" * min(size, 65536))
            p.unlink(missing_ok=True)
            return True
    except OSError:
        return False
    return False
