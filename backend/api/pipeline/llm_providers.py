"""Plug-and-play multi-provider LLM adapter for OmniMed-RAG.

Supports switching providers strictly via environment variables (no code changes):
- gemini             (Google Gemini native generateContent API)
- openai             (OpenAI Chat Completions API)
- anthropic          (Anthropic Messages API)
- groq               (Groq OpenAI-compatible API)
- openrouter         (OpenRouter OpenAI-compatible API)
- deepseek           (DeepSeek OpenAI-compatible API)
- ollama             (Local Ollama server, no API key required)
- openai_compatible  (Any custom OpenAI-compatible endpoint via LLM_API_BASE_URL)
- auto               (First provider with an API key set, else local_grounded)
- local_grounded     (Offline deterministic extractive fallback)
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any

import httpx

from api.config import Settings, get_settings

PROVIDER_SPECS: dict[str, dict[str, Any]] = {
    "gemini": {
        "protocol": "gemini",
        "label": "Google Gemini",
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-3.5-flash-lite",
        "fallback_models": ("gemini-flash-lite-latest", "gemini-flash-latest"),
        "env_keys": ("LLM_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "requires_key": True,
    },
    "openai": {
        "protocol": "openai",
        "label": "OpenAI",
        "default_base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "env_keys": ("LLM_API_KEY", "OPENAI_API_KEY"),
        "requires_key": True,
    },
    "anthropic": {
        "protocol": "anthropic",
        "label": "Anthropic Claude",
        "default_base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-sonnet-4-20250514",
        "env_keys": ("LLM_API_KEY", "ANTHROPIC_API_KEY"),
        "requires_key": True,
    },
    "groq": {
        "protocol": "openai",
        "label": "Groq",
        "default_base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "env_keys": ("LLM_API_KEY", "GROQ_API_KEY"),
        "requires_key": True,
    },
    "openrouter": {
        "protocol": "openai",
        "label": "OpenRouter",
        "default_base_url": "https://openrouter.ai/api/v1",
        "default_model": "google/gemini-2.0-flash-001",
        "env_keys": ("LLM_API_KEY", "OPENROUTER_API_KEY"),
        "requires_key": True,
    },
    "deepseek": {
        "protocol": "openai",
        "label": "DeepSeek",
        "default_base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "env_keys": ("LLM_API_KEY", "DEEPSEEK_API_KEY"),
        "requires_key": True,
    },
    "ollama": {
        "protocol": "openai",
        "label": "Ollama (Local)",
        "default_base_url": "http://localhost:11434/v1",
        "default_model": "llama3.2",
        "env_keys": ("LLM_API_KEY",),
        "requires_key": False,
    },
    "openai_compatible": {
        "protocol": "openai",
        "label": "Custom OpenAI-Compatible",
        "default_base_url": "",
        "default_model": "gpt-4o-mini",
        "env_keys": ("LLM_API_KEY",),
        "requires_key": False,
    },
    "local_grounded": {
        "protocol": "local",
        "label": "Local Grounded Synthesizer (Offline)",
        "default_base_url": "",
        "default_model": "grounded-evidence-synthesizer-v1",
        "env_keys": (),
        "requires_key": False,
    },
}

AUTO_PRIORITY = ("gemini", "openai", "anthropic", "groq", "openrouter", "deepseek")


@dataclass
class ResolvedLLMConfig:
    configured_provider: str
    active_provider: str
    protocol: str
    base_url: str
    model: str
    api_key: str
    requires_key: bool
    ready: bool
    fallback_to_local: bool
    timeout_seconds: int
    max_tokens: int
    temperature: float


@dataclass
class LLMCallResult:
    text: str | None
    provider: str
    model: str
    used_fallback: bool = False
    error: str | None = None


def _read_key_for_provider(provider: str, settings: Settings) -> str:
    spec = PROVIDER_SPECS[provider]
    for env_name in spec["env_keys"]:
        attr_val = getattr(settings, env_name.lower(), "")
        if attr_val and str(attr_val).strip():
            return str(attr_val).strip()
        env_val = os.getenv(env_name, "")
        if env_val.strip():
            return env_val.strip()
    return ""


def _sanitize_error(err: str, secret: str = "") -> str:
    clean = str(err)
    if secret and len(secret) >= 6:
        clean = clean.replace(secret, "[REDACTED]")
    clean = re.sub(r"AIza[A-Za-z0-9_-]{12,}", "[REDACTED]", clean)
    clean = re.sub(r"sk-[A-Za-z0-9_-]{12,}", "[REDACTED]", clean)
    clean = " ".join(clean.split())
    return clean[:200]


def resolve_llm_config(settings: Settings | None = None) -> ResolvedLLMConfig:
    s = settings or get_settings()
    configured = (s.llm_provider or "local_grounded").strip().lower()
    active = configured

    if configured == "auto":
        active = "local_grounded"
        for candidate in AUTO_PRIORITY:
            if _read_key_for_provider(candidate, s):
                active = candidate
                break
    elif configured not in PROVIDER_SPECS:
        active = "local_grounded"

    spec = PROVIDER_SPECS[active]
    api_key = _read_key_for_provider(active, s)
    base_url = (s.llm_api_base_url or "").strip() or spec["default_base_url"]
    model = (s.llm_model_name or "").strip() or spec["default_model"]

    if active == "local_grounded":
        ready = True
    elif active == "openai_compatible":
        ready = bool(base_url)
    elif spec["requires_key"]:
        ready = bool(api_key and base_url)
    else:
        ready = bool(base_url)

    return ResolvedLLMConfig(
        configured_provider=configured,
        active_provider=active,
        protocol=spec["protocol"],
        base_url=base_url.rstrip("/"),
        model=model,
        api_key=api_key,
        requires_key=spec["requires_key"],
        ready=ready,
        fallback_to_local=bool(s.llm_fallback_to_local),
        timeout_seconds=int(s.llm_timeout_seconds),
        max_tokens=int(s.llm_max_tokens),
        temperature=float(s.llm_temperature),
    )


def get_llm_status(settings: Settings | None = None) -> dict[str, Any]:
    """Returns safe public LLM configuration status (never exposes API keys)."""
    cfg = resolve_llm_config(settings)
    return {
        "configured_provider": cfg.configured_provider,
        "active_provider": cfg.active_provider,
        "active_model": cfg.model,
        "protocol": cfg.protocol,
        "api_key_present": bool(cfg.api_key),
        "ready": cfg.ready,
        "fallback_to_local": cfg.fallback_to_local,
        "supported_providers": [
            {
                "id": pid,
                "label": spec["label"],
                "default_model": spec["default_model"],
                "requires_key": spec["requires_key"],
            }
            for pid, spec in PROVIDER_SPECS.items()
        ],
    }


def _call_gemini(
    cfg: ResolvedLLMConfig,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    model_override: str | None = None,
) -> str:
    model = model_override or cfg.model
    url = f"{cfg.base_url}/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": cfg.max_tokens,
        },
    }
    resp = httpx.post(
        url,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": cfg.api_key,
        },
        json=payload,
        timeout=cfg.timeout_seconds,
    )
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini returned no candidates.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(
        p.get("text", "")
        for p in parts
        if isinstance(p, dict) and not p.get("thought")
    ).strip()
    if not text:
        raise ValueError("Gemini returned empty text content.")
    return text


def _call_openai_compatible(
    cfg: ResolvedLLMConfig,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> str:
    url = f"{cfg.base_url}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    resp = httpx.post(
        url,
        headers=headers,
        json={
            "model": cfg.model,
            "temperature": temperature,
            "max_tokens": cfg.max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=cfg.timeout_seconds,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["choices"][0]["message"]["content"].strip()
    if not text:
        raise ValueError(f"{cfg.active_provider} returned empty completion text.")
    return text


def _call_anthropic(
    cfg: ResolvedLLMConfig,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> str:
    url = f"{cfg.base_url}/messages"
    resp = httpx.post(
        url,
        headers={
            "Content-Type": "application/json",
            "x-api-key": cfg.api_key,
            "anthropic-version": "2023-06-01",
        },
        json={
            "model": cfg.model,
            "system": system_prompt,
            "temperature": temperature,
            "max_tokens": cfg.max_tokens,
            "messages": [{"role": "user", "content": user_prompt}],
        },
        timeout=cfg.timeout_seconds,
    )
    resp.raise_for_status()
    data = resp.json()
    blocks = data.get("content") or []
    text = "".join(
        b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"
    ).strip()
    if not text:
        raise ValueError("Anthropic returned empty content.")
    return text


def generate_with_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float | None = None,
    settings: Settings | None = None,
) -> LLMCallResult:
    """Invokes the active configured LLM provider and reports exact provenance."""
    cfg = resolve_llm_config(settings)
    if cfg.protocol == "local":
        return LLMCallResult(
            text=None,
            provider="local_grounded",
            model=PROVIDER_SPECS["local_grounded"]["default_model"],
        )

    if not cfg.ready:
        err = f"Provider '{cfg.active_provider}' is missing required API key or base URL."
        return LLMCallResult(
            text=None,
            provider="local_grounded" if cfg.fallback_to_local else cfg.active_provider,
            model=PROVIDER_SPECS["local_grounded"]["default_model"] if cfg.fallback_to_local else cfg.model,
            used_fallback=cfg.fallback_to_local,
            error=err,
        )

    temp = cfg.temperature if temperature is None else temperature
    try:
        if cfg.protocol == "gemini":
            spec_fallbacks = PROVIDER_SPECS["gemini"].get("fallback_models", ())
            models_to_try = [cfg.model] + [m for m in spec_fallbacks if m != cfg.model]
            last_exc: Exception | None = None
            for model_name in models_to_try:
                try:
                    text = _call_gemini(cfg, system_prompt, user_prompt, temp, model_override=model_name)
                    return LLMCallResult(
                        text=text,
                        provider=cfg.active_provider,
                        model=model_name,
                        used_fallback=False,
                    )
                except httpx.HTTPStatusError as http_exc:
                    last_exc = http_exc
                    if http_exc.response is not None and http_exc.response.status_code in {404, 429, 503}:
                        continue
                    raise
            assert last_exc is not None
            raise last_exc
        elif cfg.protocol == "anthropic":
            text = _call_anthropic(cfg, system_prompt, user_prompt, temp)
        else:
            text = _call_openai_compatible(cfg, system_prompt, user_prompt, temp)
        return LLMCallResult(
            text=text,
            provider=cfg.active_provider,
            model=cfg.model,
            used_fallback=False,
        )
    except Exception as exc:
        safe_err = _sanitize_error(f"{type(exc).__name__}: {exc}", secret=cfg.api_key)
        return LLMCallResult(
            text=None,
            provider="local_grounded" if cfg.fallback_to_local else cfg.active_provider,
            model=PROVIDER_SPECS["local_grounded"]["default_model"] if cfg.fallback_to_local else cfg.model,
            used_fallback=cfg.fallback_to_local,
            error=safe_err,
        )
