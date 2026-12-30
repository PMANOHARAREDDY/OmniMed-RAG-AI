"""DRF JWT authentication and query ownership helpers for OmniMed-RAG."""
from __future__ import annotations

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import NotAuthenticated, PermissionDenied

from api.models import Query, User
from api.security import decode_access_token


class OmniMedJWTAuthentication(BaseAuthentication):
    """Authenticates optional Bearer JWT tokens against api.models.User."""

    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header:
            return None
        parts = header.split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            return None
        payload = decode_access_token(parts[1].strip())
        user_id = payload.get("sub")
        user = User.objects.filter(pk=user_id).first()
        if user is None:
            return None
        return (user, payload)

    def authenticate_header(self, request) -> str:
        return "Bearer"


def require_user(request) -> User:
    user = getattr(request, "user", None)
    if user is None or not isinstance(user, User):
        raise NotAuthenticated("Authentication required.")
    return user


def is_admin_user(user: User | None) -> bool:
    return isinstance(user, User) and user.role in {"admin", "researcher"}


def require_admin(request) -> User:
    user = require_user(request)
    if not is_admin_user(user):
        raise PermissionDenied("Admin or researcher role required.")
    return user


def authorize_query_access(query: Query, user: User | None) -> None:
    """Enforces ownership for authenticated queries while keeping anonymous demo queries usable."""
    if query.user_id is None:
        return
    if user is None or not isinstance(user, User):
        raise NotAuthenticated("Authentication required for this query.")
    if query.user_id != user.id and user.role not in {"researcher", "admin"}:
        raise PermissionDenied("Access denied.")
