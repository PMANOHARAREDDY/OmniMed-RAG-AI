"""API URL routing for OmniMed-RAG (accepts optional trailing slashes)."""
from __future__ import annotations

from django.urls import re_path

from api import views

urlpatterns = [
    # Admin / Researcher Analytics & LLM Status (protected by require_admin)
    re_path(r"^admin/analytics/?$", views.admin_analytics, name="admin-analytics"),
    re_path(r"^llm/status/?$", views.llm_status, name="llm-status"),
    # Authentication
    re_path(r"^auth/register/?$", views.auth_register, name="auth-register"),
    re_path(r"^auth/login/?$", views.auth_login, name="auth-login"),
    re_path(r"^auth/me/?$", views.auth_me, name="auth-me"),
    # Evaluation & KG Stats (static paths before dynamic query_id)
    re_path(r"^evaluation/reference/?$", views.get_reference_benchmark, name="eval-reference"),
    re_path(r"^evaluation/live/latest/?$", views.get_latest_live_evaluation, name="eval-live-latest"),
    re_path(r"^evaluation/live/run/?$", views.trigger_live_evaluation, name="eval-live-run"),
    re_path(r"^evaluation/kg-stats/?$", views.get_kg_stats, name="eval-kg-stats"),
    # Audit Logging
    re_path(r"^audit/?$", views.list_audit_logs, name="audit-list"),
    re_path(r"^audit/(?P<query_id>[^/]+)/?$", views.get_audit_detail, name="audit-detail"),
    # Health Queries & Multimodal Workflow
    re_path(r"^queries/?$", views.create_query, name="query-create"),
    re_path(r"^queries/(?P<query_id>[^/]+)/image/file/?$", views.get_image_file, name="image-file"),
    re_path(r"^queries/(?P<query_id>[^/]+)/image/review/?$", views.review_image_description, name="image-review"),
    re_path(r"^queries/(?P<query_id>[^/]+)/image/?$", views.QueryImageView.as_view(), name="image-upload-delete"),
    re_path(r"^queries/(?P<query_id>[^/]+)/process/?$", views.process_query, name="query-process"),
    re_path(r"^queries/(?P<query_id>[^/]+)/status/?$", views.get_query_status, name="query-status"),
    re_path(r"^queries/(?P<query_id>[^/]+)/?$", views.get_query_result, name="query-detail"),
]
