"""Vietnamese Scam Text Classifier (Local TF-IDF + Optional PhoBERT/Transformer).

Provides calibrated scam probability for Vietnamese messages after adversarial
normalization. Runs offline out-of-the-box using ``models/vn_scam_text_tfidf.joblib``
and optionally switches to a fine-tuned HuggingFace checkpoint (e.g. PhoBERT)
when ``USE_PHOBERT_MODEL=true`` is set in ``.env``.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any

from backend.app.risk.text_normalizer import normalize_for_scam_detection


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TFIDF_MODEL_PATH = PROJECT_ROOT / "models" / "vn_scam_text_tfidf.joblib"

_tfidf_cache: Any = None
_tfidf_load_attempted = False
_transformer_cache: Any = None
_transformer_load_attempted = False


@dataclass
class VnTextModelResult:
    available: bool
    probability: float  # 0.0 .. 1.0 probability of scam
    risk_score: int     # 0 .. 100
    label: str          # "scam" | "legitimate" | "unavailable"
    model_name: str
    predicted_scam_type: str = "none"


def reset_vn_text_model_cache() -> None:
    global _tfidf_cache, _tfidf_load_attempted, _transformer_cache, _transformer_load_attempted
    _tfidf_cache = None
    _tfidf_load_attempted = False
    _transformer_cache = None
    _transformer_load_attempted = False


def _load_transformer_pipeline() -> Any:
    global _transformer_cache, _transformer_load_attempted
    if _transformer_load_attempted:
        return _transformer_cache
    _transformer_load_attempted = True

    if os.getenv("USE_PHOBERT_MODEL", "false").strip().lower() != "true":
        return None
    model_id = os.getenv("PHOBERT_MODEL_ID", "").strip()
    if not model_id:
        return None
    try:
        from transformers import pipeline

        _transformer_cache = pipeline(
            "text-classification",
            model=model_id,
            truncation=True,
            max_length=256,
        )
        return _transformer_cache
    except Exception:
        return None


def _load_tfidf_bundle() -> dict[str, Any] | None:
    global _tfidf_cache, _tfidf_load_attempted
    if _tfidf_load_attempted:
        return _tfidf_cache
    _tfidf_load_attempted = True

    configured = os.getenv("VN_TEXT_MODEL_PATH", "").strip()
    candidate = Path(configured) if configured else DEFAULT_TFIDF_MODEL_PATH
    if not candidate.is_file():
        return None
    try:
        import joblib

        loaded = joblib.load(candidate)
        if isinstance(loaded, dict) and "binary_model" in loaded:
            _tfidf_cache = loaded
            return _tfidf_cache
    except Exception:
        return None
    return None


def predict_vietnamese_scam_text(text: str) -> VnTextModelResult:
    """Predict scam probability for a Vietnamese text message."""
    if not text or not text.strip():
        return VnTextModelResult(
            available=False,
            probability=0.0,
            risk_score=0,
            label="unavailable",
            model_name="unavailable",
        )

    normalized = normalize_for_scam_detection(text)
    feature_text = f"{normalized.cleaned_text}\n{normalized.normalized_ascii}".strip()

    transformer_pipe = _load_transformer_pipeline()
    if transformer_pipe is not None:
        try:
            preds = transformer_pipe(normalized.cleaned_text[:1000])
            top = preds[0] if isinstance(preds, list) and preds else {}
            raw_label = str(top.get("label") or "").lower()
            score = float(top.get("score") or 0.0)
            positive_label = os.getenv('PHOBERT_SCAM_LABEL', 'LABEL_1').lower()
            known_positive = {'scam', 'spam', 'phishing', positive_label}
            if raw_label not in known_positive | {'legitimate', 'safe', 'ham', 'label_0', '0'}:
                raise ValueError('Unknown transformer label mapping')
            is_scam = raw_label in known_positive
            prob = score if is_scam else (1.0 - score)
            return VnTextModelResult(
                available=True,
                probability=round(prob, 4),
                risk_score=int(round(prob * 100)),
                label="scam" if prob >= 0.55 else "legitimate",
                model_name=os.getenv("PHOBERT_MODEL_ID", "phobert-finetuned"),
            )
        except Exception:
            pass

    bundle = _load_tfidf_bundle()
    if bundle is None:
        return VnTextModelResult(
            available=False,
            probability=0.0,
            risk_score=0,
            label="unavailable",
            model_name="unavailable",
        )

    binary_model = bundle["binary_model"]
    type_model = bundle.get("type_model")
    try:
        probs = binary_model.predict_proba([feature_text])[0]
        classes = list(binary_model.classes_)
        scam_idx = classes.index(1) if 1 in classes else classes.index('scam')
        prob = float(probs[scam_idx])
        if not 0 <= prob <= 1:
            raise ValueError('Invalid model probability')
    except Exception:
        return VnTextModelResult(available=False, probability=0., risk_score=0,
                                 label='unavailable', model_name='unavailable')

    scam_type = "none"
    if prob >= 0.55 and type_model is not None:
        try:
            scam_type = str(type_model.predict([feature_text])[0])
        except Exception:
            scam_type = "phishing"

    return VnTextModelResult(
        available=True,
        probability=round(prob, 4),
        risk_score=int(round(prob * 100)),
        label="scam" if prob >= 0.55 else "legitimate",
        model_name=str(bundle.get("model_name") or "vn_scam_text_tfidf"),
        predicted_scam_type=scam_type,
    )
