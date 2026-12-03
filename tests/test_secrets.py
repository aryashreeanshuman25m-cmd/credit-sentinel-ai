"""No API key may reach a logged or committed file (refresh-results push was blocked on 4-Dec-2026)."""
import json

import pytest

from pipeline import guard, llm

FAKE = "AIza" + "Sy" + "X" * 33  # same shape as a Google API key, not a real one


def test_redact_patterns(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE)
    msg = f"404 Client Error: Not Found for url: https://generativelanguage.googleapis.com/x:gen?key={FAKE}"
    out = llm.redact(msg)
    assert FAKE not in out and "AIza" not in out and "[REDACTED]" in out
    assert "sk-ant-" not in llm.redact("token sk-ant-api03-abcdefghijklmnop")
    assert llm.redact("plain text 1.25x") == "plain text 1.25x"


class _Resp:
    status_code = 404
    text = "not found"

    def json(self):
        return {"error": {"message": "models/gemini-x is not found"}}


def test_gemini_error_has_no_key_or_url(monkeypatch):
    import requests

    seen = {}

    def fake_post(url, **kw):
        seen["url"], seen["kw"] = url, kw
        return _Resp()

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", FAKE)
    monkeypatch.setattr(requests, "post", fake_post)
    with pytest.raises(llm.LLMError) as e:
        llm.complete("s", "u")
    assert FAKE not in str(e.value) and "?key=" not in str(e.value) and "HTTP 404" in str(e.value)
    assert FAKE not in seen["url"] and "params" not in seen["kw"]           # key not in the URL
    assert seen["kw"]["headers"]["x-goog-api-key"] == FAKE                  # sent as a header


def test_guard_log_redacts(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE)
    path = tmp_path / "log.csv"
    guard.log(path, [{"module": "A5", "detail": f"url?key={FAKE}"}])
    assert FAKE not in path.read_text()


def test_stage_error_and_refresh_log_redacted(tmp_path, monkeypatch):
    from pipeline import run_pipeline

    monkeypatch.setenv("GEMINI_API_KEY", FAKE)
    path = tmp_path / "refresh_log.csv"
    run_pipeline.append_log(path, [{"stage": "x", "status": "error", "error": f"HTTPError ...?key={FAKE}",
                                    "extra": json.dumps({"u": FAKE})}], "results", "2026-12-04T00:00:00Z")
    assert FAKE not in path.read_text()
