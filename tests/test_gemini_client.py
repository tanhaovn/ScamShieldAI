import io
import json
import urllib.error

import pytest

from backend.app.ai import gemini_client


class _Response:
    def __init__(self, body):
        self._body = json.dumps(body).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def _http_error(code, body=""):
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(body.encode("utf-8")))


def _ok(text, thought=None):
    parts = []
    if thought:
        parts.append({"text": thought, "thought": True})
    parts.append({"text": text})
    return _Response({"candidates": [{"content": {"parts": parts}}]})


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", '  "test-key"  ')
    monkeypatch.delenv("GEMINI_VISION_MODEL", raising=False)
    monkeypatch.setattr(gemini_client.time, "sleep", lambda _s: None)


def test_api_key_is_trimmed_of_quotes():
    assert gemini_client.get_api_key() == "test-key"


def test_retired_model_is_replaced(monkeypatch):
    monkeypatch.setenv("GEMINI_VISION_MODEL", "gemini-1.5-flash")
    models = gemini_client.candidate_models("GEMINI_VISION_MODEL")
    assert models[0] == gemini_client.DEFAULT_MODEL
    assert "gemini-1.5-flash" not in models


def test_falls_back_to_next_model_on_404(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        if "missing-model" in request.full_url:
            raise _http_error(404, "not found")
        return _ok("Kết quả", thought="internal reasoning")

    monkeypatch.setattr(gemini_client.urllib.request, "urlopen", fake_urlopen)
    text, model = gemini_client.generate_content([{"text": "hi"}], models=["missing-model", "good-model"])
    assert text == "Kết quả"  # thought part excluded
    assert model == "good-model"
    assert len(calls) == 2


def test_invalid_key_gives_clear_message(monkeypatch):
    def fake_urlopen(request, timeout):
        raise _http_error(400, '{"error":{"status":"INVALID_ARGUMENT","details":[{"reason":"API_KEY_INVALID"}]}}')

    monkeypatch.setattr(gemini_client.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(gemini_client.GeminiError, match="không hợp lệ"):
        gemini_client.generate_content([{"text": "hi"}], models=["m"])


def test_output_budget_leaves_room_for_thinking(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen.update(json.loads(request.data))
        return _ok("ok")

    monkeypatch.setattr(gemini_client.urllib.request, "urlopen", fake_urlopen)
    gemini_client.generate_content([{"text": "hi"}], models=["m"], max_output_tokens=180)
    assert seen["generationConfig"]["maxOutputTokens"] >= gemini_client.MIN_OUTPUT_TOKENS


def test_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(gemini_client.GeminiError, match="chưa được cấu hình"):
        gemini_client.generate_content([{"text": "hi"}], models=["m"])
