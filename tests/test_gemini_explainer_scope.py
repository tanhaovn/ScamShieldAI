from backend.app.ai.gemini_explainer import _is_question_in_scope


CONTEXT = {
    "existing_explanation": "Ảnh có dấu hiệu yêu cầu chuyển tiền gấp.",
    "analyzed_text_excerpt": "Bấm vào đường link để xác minh tài khoản.",
    "evidence": [{"observation": "Yêu cầu cung cấp OTP"}],
}


def test_rejects_unrelated_question():
    assert not _is_question_in_scope("Hôm nay thời tiết thế nào?", CONTEXT)


def test_accepts_question_about_image_link():
    assert _is_question_in_scope("Bấm vào link trong ảnh có sao không?", CONTEXT)


def test_accepts_question_about_gradcam():
    assert _is_question_in_scope("Grad-CAM có nghĩa gì?", CONTEXT)


def test_accepts_question_using_scan_context_words():
    assert _is_question_in_scope("OTP này dùng để làm gì?", CONTEXT)


def test_rejects_generic_small_talk():
    assert not _is_question_in_scope("Kể cho tôi một câu chuyện vui", CONTEXT)
