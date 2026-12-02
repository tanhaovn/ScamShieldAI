import json

from fastapi.testclient import TestClient

from backend.app.ai import vlm_image_analyzer
from backend.app.api.routers import scans
from backend.app.main import app


def test_gemini_key_enables_vision_unless_explicitly_disabled(monkeypatch):
    monkeypatch.delenv("USE_VLM_ANALYZER", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert vlm_image_analyzer._enabled() is True

    monkeypatch.setenv("USE_VLM_ANALYZER", "false")
    assert vlm_image_analyzer._enabled() is False


def test_vision_ai_receives_gradcam_and_reports_usage(tmp_path, monkeypatch):
    image = tmp_path / "original.jpg"
    heatmap = tmp_path / "original.gradcam.jpg"
    image.write_bytes(b"image")
    heatmap.write_bytes(b"heatmap")
    received = {}

    def fake_vision(paths, prompt):
        received["paths"] = paths
        received["prompt"] = prompt
        return json.dumps({
            "verdict": "suspicious",
            "confidence": 0.8,
            "summary": "Ảnh yêu cầu xác minh tài khoản qua trang lạ.",
            "evidence": [{
                "observation": "Biểu mẫu đăng nhập",
                "location": "phía trên, bên trái",
                "why_risky": "Có thể thu thập mật khẩu.",
            }],
        }), "gemini-test"

    monkeypatch.setattr(vlm_image_analyzer, "_enabled", lambda: True)
    monkeypatch.setattr(vlm_image_analyzer, "get_api_key", lambda: "configured")
    monkeypatch.setattr(vlm_image_analyzer, "_call_gemini_vision", fake_vision)

    result = vlm_image_analyzer.analyze_image_context(
        str(image), gradcam_path=str(heatmap),
        gradcam_focus_regions=["phía trên, bên trái"], image_model_label="phishing",
    )

    assert result.explanation_source == "vision_language_model"
    assert result.gradcam_used is True
    assert received["paths"] == [str(image), str(heatmap)]
    assert "phía trên, bên trái" in received["prompt"]
    assert result.to_dict()["gradcam_used"] is True


def test_followup_ai_receives_resnet_context_without_claiming_to_see_heatmap(monkeypatch):
    received = {}

    def fake_explanation(*, question, context, language):
        received.update(context)
        return "Bản đồ nhiệt chỉ cho biết vùng ảnh hưởng đến dự đoán.", "gemini-test"

    monkeypatch.setattr(scans, "explain_scan_result", fake_explanation)
    with TestClient(app) as client:
        response = client.post("/explain-result", json={
            "question": "Vì sao ảnh này bị đánh dấu?",
            "source_type": "image",
            "image_model": {
                "label": "phishing", "score": 77,
                "gradcam_target_class": "phishing",
                "gradcam_focus_regions": ["phía trên, bên trái"],
            },
        })

    assert response.status_code == 200
    assert received["image_model"]["score"] == 77
    assert received["image_model"]["gradcam_focus_regions"] == ["phía trên, bên trái"]
