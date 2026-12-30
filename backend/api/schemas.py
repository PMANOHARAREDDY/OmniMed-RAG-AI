"""Shared domain constants and types for OmniMed-RAG."""
from __future__ import annotations

PIPELINE_CONFIG_IDS = ("C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7")
LANGUAGE_CHOICES = ("auto", "en", "kn", "kn-en")
IMAGE_CONDITIONS = ("text_only", "uncorrected_vlm", "reviewed_vlm")
CLAIM_TYPES = ("information", "recommendation", "dosage", "urgency")
VERDICT_TYPES = ("supported", "contradicted", "unresolved")
RESPONSE_MODE_LABELS = (
    "Supported",
    "Partially supported",
    "Contradicted",
    "Unresolved",
    "Emergency escalation",
    "Abstained",
)

SAFETY_DISCLAIMER = (
    "OmniMed-RAG is a research prototype for preliminary consumer-health information only. "
    "It does not diagnose patients, prescribe treatment, or replace licensed medical professionals."
)

IMAGE_WARNING = (
    "Image interpretation is severely limited and uncertain. OmniMed-RAG cannot diagnose "
    "a disease or condition from an image alone. Please review and correct the description."
)
