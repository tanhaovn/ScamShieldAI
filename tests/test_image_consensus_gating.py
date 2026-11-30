from types import SimpleNamespace

from PIL import Image
import pytest

import backend.app.services.analysis as analysis_service
from backend.app.risk.risk_engine import RiskResult
from backend.app.ai.phishvn_url_model import PhishVNTextResult


@pytest.mark.parametrize(
    "verdict,vision_score,image_probability,expected_level",
    [("high_risk", 75, .8, "nguy_hiem"),
     ("suspicious", 45, .1, "nghi_ngo"),
     ("safe", 10, .8, "an_toan")],
)
def test_official_url_does_not_override_visual_evidence(
    monkeypatch, verdict, vision_score, image_probability, expected_level
):
    # Isolate all detectors: no remote APIs, model loading or database writes.
    monkeypatch.setattr(analysis_service, "analyze_text", lambda _: RiskResult(
        risk_score=0, risk_level="an_toan", scam_type="none", highlighted_terms=[]))
    monkeypatch.setattr(analysis_service, "analyze_urls_in_text", lambda _: PhishVNTextResult(
        available=False, model_name="test", risk_score=0, predictions=[]))
    monkeypatch.setattr(analysis_service, "check_google_safe_browsing", lambda _: SimpleNamespace(
        matches=[], risk_score=0, to_dict=lambda: {}))
    monkeypatch.setattr(analysis_service, "analyze_image_visual", lambda *args, **kwargs: SimpleNamespace(
        visual_score=0, flags=[]))
    monkeypatch.setattr(analysis_service, "analyze_phishing_image", lambda _: SimpleNamespace(
        available=True, probability=image_probability,
        label="phishing" if image_probability >= .5 else "legitimate", explanation="test"))
    monkeypatch.setattr(analysis_service, "analyze_image_context", lambda *args, **kwargs: SimpleNamespace(
        available=True, verdict=verdict, confidence=.95, risk_score=vision_score,
        risk_indicators=["Visual evidence"], observed_text=[], reasoning="Test finding",
        recommended_action="Verify independently", model_name="test", note="",
        explanation_source="vision_language_model", explanation_items=[]))

    payload = analysis_service.analyze_content_payload("https://google.com", image_path="test.png")

    assert payload["risk_level"] == expected_level
    if verdict == "high_risk":
        assert payload["risk_score"] >= 60
    elif verdict == "suspicious":
        assert payload["risk_score"] >= 25
    else:
        assert payload["risk_score"] <= 15


def test_confident_vlm_safe_overrides_isolated_resnet_false_positive(tmp_path, monkeypatch):
    image_path = tmp_path / "ordinary-person.jpg"
    Image.new("RGB", (640, 480), color=(185, 175, 165)).save(image_path)

    monkeypatch.setattr(
        analysis_service,
        "analyze_phishing_image",
        lambda _path: SimpleNamespace(
            available=True,
            probability=0.80,
            label="phishing",
            explanation="Noisy ResNet prediction",
            gradcam_available=False,
            gradcam_path="",
            gradcam_target_class="phishing",
            gradcam_note="",
            gradcam_focus_regions=[],
        ),
    )
    monkeypatch.setattr(
        analysis_service,
        "analyze_image_visual",
        lambda _path, use_deepfake_model=False: SimpleNamespace(visual_score=0, flags=[]),
    )
    monkeypatch.setattr(
        analysis_service,
        "analyze_image_context",
        lambda *_args, **_kwargs: SimpleNamespace(
            available=True,
            verdict="safe",
            confidence=0.95,
            risk_score=10,
            risk_indicators=["Ảnh người ngồi trong phòng"],
            observed_text=[],
            reasoning="Không có dấu hiệu lừa đảo trong ảnh đời thường.",
            recommended_action="Không cần hành động.",
            model_name="gemini-test",
            note="",
            chain_of_thought=[],
            explanation_source="vision_language_model",
            explanation_items=[
                {
                    "observation": "Ảnh người ngồi trong phòng",
                    "location": "toàn ảnh",
                    "why_risky": "Không có yêu cầu chuyển tiền hay cung cấp thông tin.",
                }
            ],
        ),
    )

    payload = analysis_service.analyze_content_payload(
        "", image_path=str(image_path), qr_codes=[]
    )

    assert payload["image_model_score"] == 80
    assert payload["vlm_analysis"]["verdict"] == "safe"
    assert payload["risk_level"] == "an_toan"
    assert payload["risk_score"] <= 15
    assert payload["scam_type"] != "phishing"
