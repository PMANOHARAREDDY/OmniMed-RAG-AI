"""Root URL configuration for OmniMed-RAG Django backend."""
from __future__ import annotations

from django.contrib import admin
from django.urls import include, path, re_path

from api.views import health_check, root_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", root_view, name="root"),
    re_path(r"^api/health/?$", health_check, name="api-health"),
    path("api/", include("api.urls")),
]
