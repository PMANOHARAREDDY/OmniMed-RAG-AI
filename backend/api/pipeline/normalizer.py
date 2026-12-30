"""Query normalization and English / Kannada / Kannada-English code-mixed language detection."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Kannada Unicode range: U+0C80–U+0CFF
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_MULTI_SPACE_RE = re.compile(r"\s+")

# Romanized Kannada markers & glossary for code-mixed retrieval alignment
_KANNADA_ROMAN_MARKERS = {
    "jvara": "fever",
    "jwara": "fever",
    "tale": "head",
    "talenovu": "headache",
    "novu": "pain",
    "ede": "chest",
    "edeyalli": "in chest",
    "usiru": "breathing",
    "usirata": "breathing",
    "kemmu": "cough",
    "gontu": "throat",
    "hotte": "stomach",
    "rakta": "blood",
    "neeru": "water",
    "charma": "skin",
    "kudalu": "hair",
    "maatre": "tablet",
    "matre": "tablet",
    "aagide": "happened",
    "bartide": "coming",
    "beku": "needed",
    "illa": "no",
    "yake": "why",
    "tumbha": "severe",
    "tumba": "very",
    "joragi": "strongly",
    "kashta": "difficulty",
    "nanna": "my",
    "nanage": "to me",
    "maga": "child",
    "garbhini": "pregnant",
    "pakshaghata": "stroke",
    "visha": "poison",
    "aathmahatya": "suicide",
    "aatmahatya": "suicide",
    "niddhe": "sleep",
    "dhadak": "palpitation",
    "oota": "swelling",
    "gaddhe": "bump",
    "gajji": "rash",
}

_KANNADA_SCRIPT_GLOSSARY = {
    "ಜ್ವರ": "fever",
    "ತಲೆನೋವು": "headache",
    "ಎದೆ": "chest",
    "ನೋವು": "pain",
    "ಉಸಿರು": "breathing",
    "ಕಷ್ಟ": "difficulty",
    "ಕೆಮ್ಮು": "cough",
    "ಗಂಟಲು": "throat",
    "ಹೊಟ್ಟೆ": "stomach",
    "ರಕ್ತ": "blood",
    "ರಕ್ತಸ್ರಾವ": "bleeding",
    "ನೀರು": "water",
    "ಚರ್ಮ": "skin",
    "ತುರಿಕೆ": "itching",
    "ಗರ್ಭಿಣಿ": "pregnant",
    "ಪಕ್ಷಘಾತ": "stroke",
    "ವಿಷ": "poison",
    "ಮೂರ್ಛೆ": "fainting",
    "ಆತ್ಮಹತ್ಯೆ": "suicide",
    "ಪ್ರಜ್ಞೆ": "consciousness",
    "ವಾಂತಿ": "vomiting",
    "ಭೇದಿ": "diarrhea",
}


@dataclass
class NormalizationResult:
    original_text: str
    normalized_text: str
    retrieval_text: str
    detected_language: str  # "en" | "kn" | "kn-en"
    kannada_hints: list[str]


def detect_language(text: str, requested_language: str = "auto") -> str:
    if requested_language in {"en", "kn", "kn-en"}:
        return requested_language

    kn_chars = len(_KANNADA_RE.findall(text))
    en_chars = len(_LATIN_RE.findall(text))
    total_alpha = kn_chars + en_chars

    if kn_chars > 0 and en_chars > 0:
        ratio = kn_chars / max(total_alpha, 1)
        if 0.08 <= ratio <= 0.85:
            return "kn-en"
        return "kn" if ratio > 0.85 else "kn-en"
    if kn_chars > 0:
        return "kn"

    # Check romanized Kannada markers
    tokens = re.findall(r"[a-z]+", text.lower())
    kn_hits = sum(1 for t in tokens if t in _KANNADA_ROMAN_MARKERS)
    if kn_hits >= 1 and len(tokens) > kn_hits:
        return "kn-en"
    if kn_hits >= 2:
        return "kn"
    return "en"


def normalize_query(text: str, requested_language: str = "auto") -> NormalizationResult:
    original = text.strip()
    # Unicode NFKC normalization + strip invisible control chars
    cleaned = unicodedata.normalize("NFKC", original)
    cleaned = "".join(ch for ch in cleaned if unicodedata.category(ch)[0] != "C" or ch in "\n\t ")
    # Normalize curly quotes/dashes
    cleaned = cleaned.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    cleaned = cleaned.replace("–", "-").replace("—", "-")
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip()

    lang = detect_language(cleaned, requested_language)
    hints: list[str] = []

    if lang in {"kn", "kn-en"}:
        low = cleaned.lower()
        for kn_term, en_gloss in _KANNADA_SCRIPT_GLOSSARY.items():
            if kn_term in cleaned and en_gloss not in low:
                hints.append(en_gloss)
        for token in re.findall(r"[a-z]+", low):
            if token in _KANNADA_ROMAN_MARKERS:
                gloss = _KANNADA_ROMAN_MARKERS[token]
                if gloss not in hints and gloss not in low:
                    hints.append(gloss)

    retrieval_text = cleaned
    if hints:
        retrieval_text = f"{cleaned} ({', '.join(dict.fromkeys(hints))})"

    return NormalizationResult(
        original_text=original,
        normalized_text=cleaned,
        retrieval_text=retrieval_text,
        detected_language=lang,
        kannada_hints=list(dict.fromkeys(hints)),
    )
