"""ASGI config for OmniMed-RAG Django backend."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "omnimed_backend.settings")
application = get_asgi_application()
