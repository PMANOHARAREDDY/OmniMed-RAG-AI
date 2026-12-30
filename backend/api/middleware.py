"""Django middleware for rate limiting and medical safety / security headers."""
from __future__ import annotations

from django.http import JsonResponse

from api.security import client_ip, rate_limiter


class SecurityAndRateLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if path.startswith("/api/") and path.rstrip("/") != "/api/health":
            if not rate_limiter.check(client_ip(request)):
                return JsonResponse(
                    {"detail": "Rate limit exceeded. Please wait before submitting additional requests."},
                    status=429,
                )
        response = self.get_response(request)
        response["X-Content-Type-Options"] = "nosniff"
        response["X-Frame-Options"] = "DENY"
        response["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response["X-OmniMed-Safety-Notice"] = "Preliminary-Info-Only-Not-Medical-Diagnosis"
        return response
