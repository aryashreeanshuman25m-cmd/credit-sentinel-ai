"""Thin LLM client with graceful fallback (Guideline §6.3, §16).

Provider is chosen from environment variables (set as GitHub / Streamlit secrets):
  ANTHROPIC_API_KEY -> Claude API      (LLM_MODEL overrides the default model name)
  GEMINI_API_KEY    -> Gemini API (free-tier fallback)
If neither key is present, `available()` is False and callers use cached or
template narratives, so scheduled runs never fail for lack of a key.
"""
from __future__ import annotations

import os
import re

DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "gemini": "gemini-3.8-flash"}


# Patterns for credentials that must never reach a committed file or a log.
_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),              # Google / Gemini API keys
    re.compile(r"sk-ant-[0-9A-Za-z_\-]{10,}"),           # Anthropic API keys
    re.compile(r"([?&](?:key|api_key|apikey|token)=)[^&\s'\"]+", re.I),  # key in a URL query
]


def redact(text) -> str:
    """Remove API keys (and any key=... URL parameter) from text before it is logged or saved."""
    out = str(text)
    for env in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        val = os.getenv(env)
        if val and len(val) >= 8:
            out = out.replace(val, "[REDACTED]")
    for pat in _SECRET_PATTERNS:
        out = pat.sub(lambda m: (m.group(1) if m.groups() else "") + "[REDACTED]", out)
    return out


class LLMError(RuntimeError):
    """Raised for a failed LLM call. The message never contains the request URL or the key."""


def provider() -> str | None:
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    return None


def available() -> bool:
    return provider() is not None


def complete(system: str, user: str, max_tokens: int = 1500, temperature: float = 0.1) -> str:
    """Return the model's text reply. Raises RuntimeError if no provider is configured."""
    p = provider()
    model = os.getenv("LLM_MODEL") or (DEFAULT_MODELS.get(p) if p else None)
    if p == "anthropic":
        import anthropic  # imported lazily so the package is optional

        client = anthropic.Anthropic()
        msg = client.messages.create(model=model, max_tokens=max_tokens, temperature=temperature,
                                     system=system, messages=[{"role": "user", "content": user}])
        return "".join(block.text for block in msg.content if getattr(block, "type", "") == "text")
    if p == "gemini":
        import requests

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {"systemInstruction": {"parts": [{"text": system}]},
                   "contents": [{"role": "user", "parts": [{"text": user}]}],
                   "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}}
        # The key goes in a header, not the URL, so no error message or log line can carry it.
        try:
            r = requests.post(url, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                              json=payload, timeout=120)
        except requests.RequestException as exc:
            raise LLMError(redact(f"Gemini request failed ({type(exc).__name__})")) from None
        if r.status_code != 200:
            try:
                msg = r.json().get("error", {}).get("message", "")
            except ValueError:
                msg = r.text[:200]
            raise LLMError(redact(f"Gemini HTTP {r.status_code} for model '{model}': {msg}"[:300]))
        try:
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, ValueError):
            raise LLMError(redact(f"Gemini returned no text for model '{model}'")) from None
    raise RuntimeError("No LLM provider configured (set ANTHROPIC_API_KEY or GEMINI_API_KEY)")
