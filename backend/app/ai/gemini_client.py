"""Shared, resilient REST client for the Gemini API.

Centralises API-key loading, model selection and error handling so both the
vision analyzer and the follow-up explainer behave the same way:

* Retired model ids (``gemini-1.0*``, ``gemini-1.5*``, ``gemini-2.0*``) are
  replaced by the current default instead of producing HTTP 404.
* If the configured model is not found, the next fallback model is tried.
* Transient errors (429 / 5xx / network) are retried with backoff.
* Output-token budget leaves room for "thinking" tokens so newer models do not
  return an empty answer, and thought parts are excluded from the result.
* Invalid / missing API keys produce a clear Vietnamese error message.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash")
RETIRED_PREFIXES = ("gemini-1.0", "gemini-1.5", "gemini-2.0", "gemini-pro")
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
# Newer Gemini models spend part of maxOutputTokens on internal reasoning.
# Keep a floor high enough that a visible answer is always produced; the
# prompts themselves limit the answer length.
MIN_OUTPUT_TOKENS = 2048


class GeminiError(RuntimeError):
    """Raised when Gemini cannot produce an answer."""


def get_api_key() -> str:
    raw = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    # Tolerate keys pasted with surrounding quotes or whitespace in .env / dashboards.
    return raw.strip().strip("\"'").strip()


def _normalise_model(name: str) -> str:
    model = (name or "").strip().strip("\"'")
    if model.startswith("models/"):
        model = model[len("models/"):]
    if not model or model.startswith(RETIRED_PREFIXES):
        return DEFAULT_MODEL
    return model


def candidate_models(env_var: str, *extra_env_vars: str) -> list[str]:
    configured = ""
    for name in (env_var, *extra_env_vars):
        configured = os.getenv(name, "").strip()
        if configured:
            break
    models = [_normalise_model(configured)]
    for fallback in FALLBACK_MODELS:
        if fallback not in models:
            models.append(fallback)
    return models


def _friendly_http_error(code: int, detail: str) -> str:
    lowered = detail.lower()
    if "api_key_invalid" in lowered or "api key not valid" in lowered or "api key expired" in lowered:
        return "GEMINI_API_KEY không hợp lệ hoặc đã hết hạn. Hãy tạo khóa mới tại Google AI Studio."
    if code == 403:
        return "GEMINI_API_KEY không có quyền gọi Gemini API (kiểm tra project đã bật Generative Language API)."
    if code == 429:
        return "Gemini đang giới hạn tần suất / hết hạn mức. Vui lòng thử lại sau."
    return f"Gemini trả về lỗi {code}: {detail[:300]}"


def _extract_text(body: dict[str, Any]) -> str:
    candidates = body.get("candidates") or []
    if not candidates:
        block = (body.get("promptFeedback") or {}).get("blockReason")
        raise GeminiError(
            f"Gemini từ chối xử lý nội dung ({block})." if block else "Gemini không trả về candidate."
        )
    parts = candidates[0].get("content", {}).get("parts", []) or []
    texts = [
        str(part.get("text", "")).strip()
        for part in parts
        if part.get("text") and not part.get("thought")
    ]
    result = "\n".join(text for text in texts if text).strip()
    if not result:
        reason = candidates[0].get("finishReason", "")
        raise GeminiError(f"Gemini trả về câu trả lời rỗng ({reason or 'không rõ lý do'}).")
    return result


def generate_content(
    parts: list[dict[str, Any]],
    *,
    models: list[str],
    temperature: float = 0.2,
    max_output_tokens: int = 512,
    timeout: float = 60,
    attempts: int = 3,
) -> tuple[str, str]:
    """Call Gemini and return ``(text, model_used)``."""
    api_key = get_api_key()
    if not api_key:
        raise GeminiError("GEMINI_API_KEY chưa được cấu hình.")

    payload = json.dumps(
        {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max(max_output_tokens, MIN_OUTPUT_TOKENS),
            },
        }
    ).encode("utf-8")

    last_error: str = "Không rõ lỗi"
    for model in models:
        request = urllib.request.Request(
            f"{API_BASE}/{model}:generateContent",
            data=payload,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )
        for attempt in range(attempts):
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    body = json.loads(response.read().decode("utf-8"))
                return _extract_text(body), model
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", errors="ignore")[:800]
                if error.code == 404:
                    # Model id unknown / retired: try the next fallback model.
                    last_error = f"Model {model} không tồn tại hoặc đã ngừng hoạt động."
                    break
                if error.code in RETRYABLE_STATUS and attempt < attempts - 1:
                    time.sleep(2 ** attempt)
                    continue
                if error.code in RETRYABLE_STATUS:
                    last_error = _friendly_http_error(error.code, detail)
                    break  # try next model, it may have separate quota
                raise GeminiError(_friendly_http_error(error.code, detail)) from error
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                last_error = f"Không kết nối được Gemini: {error}"
                if attempt < attempts - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise GeminiError("Không kết nối được Gemini. Vui lòng thử lại.") from error
    raise GeminiError(last_error)
