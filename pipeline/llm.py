"""Thin LLM client with graceful fallback (Guideline §6.3, §16).

Provider is chosen from environment variables (set as GitHub / Streamlit secrets):
  ANTHROPIC_API_KEY -> Claude API      (LLM_MODEL overrides the default model name)
  GEMINI_API_KEY    -> Gemini API (free-tier fallback)
If neither key is present, `available()` is False and callers use cached or
template narratives, so scheduled runs never fail for lack of a key.
"""
from __future__ import annotations

import os

DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "gemini": "gemini-2.0-flash"}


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
        r = requests.post(url, params={"key": os.environ["GEMINI_API_KEY"]}, json=payload, timeout=120)
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    raise RuntimeError("No LLM provider configured (set ANTHROPIC_API_KEY or GEMINI_API_KEY)")
