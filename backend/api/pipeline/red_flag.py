"""Rule-based and configurable red-flag emergency screening module."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from api.config import get_settings

DEFAULT_ESCALATION_MESSAGE = (
    "This description may indicate a medical emergency. Please contact local emergency services "
    "or seek immediate in-person medical care. Do not rely on this system for emergency decisions."
)


@dataclass
class RedFlagResult:
    triggered: bool
    matched_categories: list[str] = field(default_factory=list)
    matched_labels: list[str] = field(default_factory=list)
    matched_terms: list[str] = field(default_factory=list)
    escalation_message: str = ""
    emergency_contacts_note: str = ""
    ruleset_version: str = "1.0.0"


class RedFlagScreener:
    def __init__(self, rules_path: Path | None = None):
        self.rules_path = rules_path or get_settings().red_flags_path
        self._load_rules()

    def _load_rules(self) -> None:
        data = json.loads(self.rules_path.read_text(encoding="utf-8"))
        self.version = data.get("version", "1.0.0")
        self.escalation_message = data.get("escalation_message", DEFAULT_ESCALATION_MESSAGE)
        self.emergency_contacts_note = data.get("emergency_contacts_note", "")
        self.negation_prefixes = [p.lower() for p in data.get("negation_prefixes", [])]
        self.categories = []
        for cat in data.get("categories", []):
            compiled = [re.compile(pat, re.IGNORECASE | re.UNICODE) for pat in cat.get("patterns", [])]
            self.categories.append(
                {
                    "id": cat["id"],
                    "label": cat["label"],
                    "severity": cat.get("severity", "critical"),
                    "regexes": compiled,
                }
            )

    def _is_negated(self, text_lower: str, match_start: int) -> bool:
        window_start = max(0, match_start - 22)
        prefix = text_lower[window_start:match_start]
        # Only consider negation within the same clause (after punctuation/conjunction)
        for sep in [".", ",", ";", "but ", "however ", "except "]:
            if sep in prefix:
                prefix = prefix.split(sep)[-1]
        return any(prefix.endswith(neg) or f" {neg}" in prefix for neg in self.negation_prefixes)

    def screen(self, original_text: str, enabled: bool = True) -> RedFlagResult:
        if not enabled or not original_text.strip():
            return RedFlagResult(triggered=False, ruleset_version=self.version)

        text_lower = original_text.lower()
        matched_cats: list[str] = []
        matched_labels: list[str] = []
        matched_terms: list[str] = []

        for cat in self.categories:
            for rx in cat["regexes"]:
                for m in rx.finditer(original_text):
                    # Self-harm checks should NEVER be suppressed by casual negation heuristics
                    if cat["id"] != "suicidal_self_harm" and self._is_negated(text_lower, m.start()):
                        continue
                    if cat["id"] not in matched_cats:
                        matched_cats.append(cat["id"])
                        matched_labels.append(cat["label"])
                    snippet = m.group(0).strip()
                    if snippet and snippet not in matched_terms:
                        matched_terms.append(snippet)
                    break

        if matched_cats:
            return RedFlagResult(
                triggered=True,
                matched_categories=matched_cats,
                matched_labels=matched_labels,
                matched_terms=matched_terms[:10],
                escalation_message=self.escalation_message,
                emergency_contacts_note=self.emergency_contacts_note,
                ruleset_version=self.version,
            )
        return RedFlagResult(triggered=False, ruleset_version=self.version)


_screener_singleton: RedFlagScreener | None = None


def get_red_flag_screener() -> RedFlagScreener:
    global _screener_singleton
    if _screener_singleton is None:
        _screener_singleton = RedFlagScreener()
    return _screener_singleton
