"""Comprehensive accuracy, explainability, and edge-case test suite across URL, Image, QR, Video, Audio, Email, and Text."""
from __future__ import annotations

import cv2
import numpy as np
import pytest
from PIL import Image

from backend.app.ai.domain_intelligence import inspect_url
from backend.app.ai.reasoning_engine import execute_multimodal_reasoning
from backend.app.services import media_analysis as media
from backend.app.services import url_analysis
from backend.app.services import video_analysis as video
from backend.app.services import web_inspection as web
from backend.app.services.analysis import analyze_content_payload
from backend.app.services.conversation_risk import inspect_conversation
from backend.app.visual.qr_analysis import decode_qr_codes, inspect_qr_payload


# Sample valid EMVCo / VietQR payload structure (tag 00=01, tag 38=...A000000727..., tag 53=704, tag 54=500000, tag 59=NGUYEN VAN A)
SAMPLE_VIETQR = (
    "000201010212"
    "38540010A00000072701240006970436011012345678900208QRIBFTTA"
    "5303704"
    "5406500000"
    "5802VN"
    "5912NGUYEN VAN A"
    "62140810HOAN TIEN1"
    "6304ABCD"
)


# ==============================================================================
# 1. URL & WEBPAGE ACCURACY + CLEAR WARNINGS
# ==============================================================================


@pytest.mark.parametrize(
    "official_url",
    [
        "https://www.google.com/",
        "https://www.python.org/",
        "https://vietcombank.com.vn/",
        "https://bidv.com.vn/",
        "https://mbbank.com.vn/",
        "https://dichvucong.gov.vn/",
        "https://thuedientu.gdt.gov.vn/",
        "https://mydtu.duytan.edu.vn/Signin.aspx",
        "https://vnexpress.net/tin-tuc",
    ],
)
def test_official_and_clean_domains_have_no_false_positive(official_url):
    result = analyze_content_payload(official_url)
    assert result["risk_level"] == "an_toan", (official_url, result["risk_score"], result["explanation"])
    assert result["risk_score"] < 25
    # Must NOT display scary raw uncalibrated PhishVN percentage on safe links
    url_comp = next(c for c in result["analysis_breakdown"]["components"] if c["key"] == "url")
    assert all("97." not in f and "98." not in f for f in url_comp["findings"])


@pytest.mark.parametrize(
    "spoof_url,expected_brand,expected_official",
    [
        ("https://vietc0mbank.com/login", "vietcombank", "vietcombank.com.vn"),
        ("https://vletcombank.com/xac-minh", "vietcombank", "vietcombank.com.vn"),
        ("https://rnbbank.com/otp", "mbbank", "mbbank.com.vn"),
        ("https://sh0pee.vn/nhan-qua", "shopee", "shopee.vn"),
        ("https://dichvucong-chinhphu.top/cccd", "dichvucong", "dichvucong.gov.vn"),
        ("https://techconbank.com/verify", "techcombank", "techcombank.com.vn"),
    ],
)
def test_typosquatting_and_brand_impersonation_detected_with_clear_explanation(
    spoof_url, expected_brand, expected_official
):
    finding = inspect_url(spoof_url)
    assert finding is not None
    assert finding.impersonated_brand == expected_brand
    assert finding.official_domain == expected_official
    assert finding.score >= 50

    payload = analyze_content_payload(spoof_url)
    assert payload["risk_level"] == "nguy_hiem"
    assert payload["risk_score"] >= 60
    assert expected_official in payload["suggested_action"]


def test_apk_sideload_url_triggers_high_risk_malware_warning():
    url = "https://capnhat-dinhdanh.online/VNeID-gov.apk"
    payload = analyze_content_payload(url)
    assert payload["risk_level"] == "nguy_hiem"
    assert payload["risk_score"] >= 65
    assert any(".apk" in sig.lower() for item in payload["domain_intelligence"] for sig in item["signals"])


def test_official_portal_login_page_does_not_false_alarm_on_password_or_login_words(monkeypatch):
    def fake_fetch(value, *args, **kwargs):
        return {
            "url": "https://mydtu.duytan.edu.vn/Sites/index.aspx?p=home_infowebpart&functionid=88",
            "body": "<title>myDTU</title><h1>Quên Mật khẩu? Nhập Mật khẩu Đăng nhập</h1><form action='/Signin.aspx'><input type='password'></form>".encode("utf-8"),
            "content_type": "text/html; charset=utf-8",
            "status": 200,
            "redirects": ["https://mydtu.duytan.edu.vn/"],
        }

    monkeypatch.setattr(web, "fetch_public", fake_fetch)
    monkeypatch.setattr(web, "render_webpage", lambda *a: {"render_status": "partial", "limitation": "Asset timeout"})
    result = url_analysis.analyze_url_payload("https://mydtu.duytan.edu.vn/")
    assert result["risk_level"] == "nghi_ngo", (result["risk_score"], result["explanation"])
    assert result["risk_score"] == 0
    assert result["webpage"]["assessment"]["status"] == "insufficient_evidence"
    assert "chính thức" in result["analysis_breakdown"]["verdict"]["reason"].lower()


@pytest.mark.parametrize(
    "platform_url",
    [
        "https://www.facebook.com/share/p/19xyz",
        "https://shopee.vn/ao-thun-nam-i.12345.67890",
        "https://vn.shp.ee/ab12cd",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://laodong.vn/thoi-su/tin-tuc.ldo",
    ],
)
def test_major_platforms_behind_login_or_antibot_wall_abstain_without_fake_risk(monkeypatch, platform_url):
    monkeypatch.setattr(web, "fetch_public", lambda *a, **kw: (_ for _ in ()).throw(web.InspectionError("Trang trả về mã lỗi HTTP 403")))
    result = url_analysis.analyze_url_payload(platform_url)
    assert result["risk_level"] == "nghi_ngo", (platform_url, result["risk_score"], result["explanation"])
    assert result["risk_score"] == 0
    assert result["webpage"]["assessment"]["status"] == "insufficient_evidence"
    assert result["analysis_breakdown"]["verdict"]["label"] == "Chưa đủ dữ liệu để kết luận"


def test_partial_news_portal_has_no_phishing_score_from_court_and_stock_headlines(monkeypatch):
    baomoi_text = (
        "Báo Mới - Tin tức 24H. Nhân viên Shark Thủy khóc tại tòa án vì vừa là bị cáo, công an điều tra vụ việc. "
        + ("Tin thể thao U17 Việt Nam chiến thắng thuyết phục tại vòng bảng. " * 30)
        + "Thị trường chứng khoán: nhà đầu tư chuyển tiền sang nhóm cổ phiếu công nghệ."
    )

    def fake_fetch(value, *args, **kwargs):
        return {
            "url": "https://baomoi.com/",
            "body": f"<title>Báo Mới - Tin tức 24H</title><p>{baomoi_text}</p>".encode("utf-8"),
            "content_type": "text/html; charset=utf-8",
            "status": 200,
            "redirects": [],
        }

    monkeypatch.setattr(web, "fetch_public", fake_fetch)
    monkeypatch.setattr(web, "render_webpage", lambda *a: {"render_status": "partial"})
    result = url_analysis.analyze_url_payload("https://baomoi.com/")
    assert result["risk_level"] == "nghi_ngo", (result["risk_score"], result["explanation"])
    assert result["risk_score"] == 0
    assert result["webpage"]["assessment"]["status"] == "insufficient_evidence"


def test_shortener_redirecting_to_fake_otp_page_is_high_risk_and_clear(monkeypatch):
    def fake_fetch(value, *args, **kwargs):
        return {
            "url": "https://vietc0mbank-security.top/verify",
            "body": "<title>Xác thực Vietcombank</title><h1>Tài khoản tạm khóa, nhập mã OTP</h1><form action='/steal'><input name='otp_code' placeholder='Nhập mã OTP'></form>".encode("utf-8"),
            "content_type": "text/html; charset=utf-8",
            "status": 200,
            "redirects": ["https://bit.ly/vcb-check"],
        }

    monkeypatch.setattr(web, "fetch_public", fake_fetch)
    monkeypatch.setattr(web, "render_webpage", lambda *a: {"render_status": "ok"})
    result = url_analysis.analyze_url_payload("https://bit.ly/vcb-check")
    assert result["risk_level"] == "nguy_hiem"
    assert result["risk_score"] >= 80
    assert result["webpage"]["sensitive_fields"] == 1
    assert "vietcombank.com.vn" in result["suggested_action"]
    assert "mạo danh" in result["analysis_breakdown"]["verdict"]["reason"].lower()


# ==============================================================================
# 2. IMAGE, VIETQR, DARK-MODE QR, OCR RECOVERY & FAKE RECEIPT FORENSICS
# ==============================================================================


def test_vietqr_payload_is_decoded_into_human_readable_payment_warning():
    info = inspect_qr_payload(SAMPLE_VIETQR)
    assert info["kind"] == "payment_qr"
    assert "500.000 VNĐ" in info["summary"]
    assert "NGUYEN VAN A" in info["summary"]
    assert "CHUYỂN TIỀN ĐI" in info["summary"]
    assert "KHÔNG có chức năng quét mã để nhận tiền" in info["warning"]


def test_vietqr_with_refund_bait_triggers_high_risk_and_clear_action(tmp_path):
    img_path = tmp_path / "vietqr_bait.png"
    Image.new("RGB", (240, 240), "white").save(img_path)
    payload = analyze_content_payload(
        "Thông báo hoàn tiền đơn hàng Shopee: Vui lòng quét mã QR bên dưới để nhận tiền hoàn 500.000đ ngay.",
        image_path=str(img_path),
        qr_codes=[SAMPLE_VIETQR],
    )
    assert payload["risk_level"] == "nguy_hiem"
    assert payload["risk_score"] >= 80
    assert payload["qr_details"][0]["kind"] == "payment_qr"
    assert "CHUYỂN TIỀN ĐI" in payload["suggested_action"]


def test_dark_mode_inverted_qr_code_is_decoded(tmp_path):
    qr_matrix = cv2.QRCodeEncoder_create().encode("https://vietc0mbank.com/verify")
    qr_large = cv2.resize(qr_matrix, None, fx=10, fy=10, interpolation=cv2.INTER_NEAREST)
    # Invert to simulate white-on-black dark-mode screenshot
    inverted = cv2.bitwise_not(qr_large)
    dark_path = tmp_path / "dark_qr.png"
    cv2.imwrite(str(dark_path), inverted)

    decoded = decode_qr_codes(str(dark_path))
    assert decoded == ["https://vietc0mbank.com/verify"]


def test_ocr_misread_vietnamese_scam_screenshot_still_caught():
    noisy_ocr = "BOCONGAN - CUC OANH SAT HINH SU LENH EAT TAM GIAM VAPHAT NGUOI duong day ua tien. Chuyen tien nop phat ngay."
    payload = analyze_content_payload(noisy_ocr)
    assert payload["risk_level"] == "nguy_hiem"
    assert payload["risk_score"] >= 65


def test_tampered_bank_transfer_receipt_triggers_high_risk_warning():
    res = execute_multimodal_reasoning(
        ocr_text="Vietcombank Giao dịch thành công 15,000,000 VND. Tài khoản thụ hưởng: 0123456789. Mã giao dịch: FT26335.",
        qr_codes=[],
        visual_flags=["Phát hiện ảnh đã qua phần mềm chỉnh sửa: 'Adobe Photoshop'"],
        image_model_probability=0.35,
        phishvn_url_score=0,
    )
    assert res.verdict == "high_risk"
    assert res.risk_score >= 60
    assert "biên lai" in res.reasoning.lower()
    assert "số dư" in res.recommended_action.lower()


def test_dark_mode_benign_chat_screenshot_ignores_noisy_resnet_false_positive(tmp_path, monkeypatch):
    import backend.app.services.analysis as analysis_mod
    from types import SimpleNamespace

    chat_img = tmp_path / "zalo_dark_chat.png"
    Image.new("RGB", (600, 800), (18, 22, 28)).save(chat_img)
    monkeypatch.setattr(
        analysis_mod,
        "analyze_phishing_image",
        lambda _p: SimpleNamespace(
            available=True,
            probability=0.88,
            label="phishing",
            explanation="Model ảnh ước tính 88.0% khả năng đây là ảnh phishing.",
            gradcam_available=False,
            gradcam_path="",
            gradcam_target_class="phishing",
            gradcam_note="",
            gradcam_focus_regions=[],
        ),
    )
    chat_text = (
        "Hôm nay\nem chào thầy ạ, e là thành viên nhóm C1SE.06 trường duy tân, "
        "nhóm em muốn mời đi cafe review dự án\n18:24\n"
        "Các bạn bay ra hà nội rồi à\n18:40\nbọn em ở đà nẵng thưa thầy\n18:40"
    )
    payload = analysis_mod.analyze_content_payload(chat_text, image_path=str(chat_img), qr_codes=[])
    assert payload["risk_level"] == "an_toan", (payload["risk_score"], payload["explanation"])
    assert payload["risk_score"] == 0
    img_comp = next(c for c in payload["analysis_breakdown"]["components"] if c["key"] == "image_model")
    assert img_comp["score"] == 0


def test_zalo_hospital_surgery_borrow_money_scam_is_caught_accurately():
    scam_chat = (
        "Gửi lời chào!\nCó rảnh ko e? 10:26\nCó việc gấp cần e xử lý giúp a 10:27\n"
        "Người nhà a đag chờ ở bệnh viện để làm phẩu thuật, cần 1 số tiền..\n"
        "A vừa chuyển hết tiền trong tk qua cho người nhà, mà còn thiếu 200tr nữa 10:30"
    )
    payload = analyze_content_payload(scam_chat)
    assert payload["risk_level"] == "nguy_hiem", payload
    assert payload["risk_score"] >= 70


def test_imessage_work_from_home_zalo_funnel_scam_is_caught_accurately():
    scam_sms = (
        "Còn 28 lượt đăng ký cuối cùng! Xin chào, có phải bạn đang muốn tìm công việc không? "
        "Với mức lương là 6tr-36tr mỗi tháng đảm bảo thu nhập. Mỗi ngày bạn nhận thấp nhất 800k, "
        "kiếm tiền tại nhà đơn giản. Vui lòng liên hệ zalo ID :84904595364 https://zalo.me/84904595364"
    )
    payload = analyze_content_payload(scam_sms)
    assert payload["risk_level"] == "nguy_hiem", payload
    assert payload["risk_score"] >= 70


# ==============================================================================
# 3. AUDIO & VIDEO CALL SCAM SCENARIOS, DEDUPLICATION & VERIFICATION FLAGS
# ==============================================================================


@pytest.mark.parametrize(
    "call_transcript,expected_min_score",
    [
        ("Chào anh, tôi gọi từ Công an quận. Anh cần tải ứng dụng dịch vụ công file apk để cập nhật VNeID mức 2 ngay.", 70),
        ("Tài khoản của chị liên quan đường dây rửa tiền, hãy chuyển tiền vào tài khoản tạm giữ của cơ quan điều tra để xác minh nguồn tiền.", 72),
        ("Đơn hàng giao không thành công, hệ thống sẽ tự động trừ tiền hàng tháng 3 triệu nếu chị không chuyển khoản để hủy thẻ hội viên VIP.", 68),
        ("Mẹ ơi con là Nam đây, mạng yếu quá không tiện bật camera, mẹ chuyển gấp 15 triệu vào số tài khoản mới này giúp con nhé.", 72),
    ],
)
def test_vietnamese_phone_and_video_scam_scenarios_detected(call_transcript, expected_min_score):
    conv = inspect_conversation([{"text": call_transcript, "start": 2.0, "end": 14.0, "source": "speech"}])
    assert conv["score"] >= expected_min_score, (call_transcript, conv)
    assert conv["decision"] == "hold_for_verification"


def test_casual_poor_signal_mention_without_money_request_stays_safe():
    conv = inspect_conversation([{"text": "Alo mạng yếu quá không nghe rõ, lát nữa mình gọi lại sau nhé.", "start": 0.0, "end": 5.0, "source": "speech"}])
    assert conv["score"] == 0
    assert conv["scenario"] == "none"
    assert not conv["evidence"]


def test_repeated_video_frames_merge_into_clean_timespan(monkeypatch):
    frames_iter = [
        (0.0, Image.new("RGB", (120, 120), "white")),
        (4.0, Image.new("RGB", (120, 120), "white")),
        (8.0, Image.new("RGB", (120, 120), "white")),
    ]
    monkeypatch.setattr(video, "sample_video_frames", lambda *a: iter(frames_iter))
    monkeypatch.setattr(video, "extract_text_and_boxes", lambda *a, **kw: ("Tài khoản bị khóa, gửi mã OTP ngay", []))
    monkeypatch.setattr(video, "decode_qr_codes", lambda *a: [])

    report = video.inspect_video(b"fake", ".mp4")
    assert report["sample_count"] == 3
    assert report["score"] >= 60
    # Repeated identical text across 0s, 4s, 8s should be merged rather than triplicated!
    credentials_items = [e for e in report["evidence"] if e["quote"] == "Tài khoản bị khóa, gửi mã OTP ngay"]
    assert len(credentials_items) <= 2
    assert credentials_items[0]["start"] == 0.0
    assert credentials_items[0]["end"] == 8.0


def test_deepfake_style_evasive_call_gives_specific_callback_action(monkeypatch):
    monkeypatch.setattr(media, "decode_media", lambda *a: np.ones(16000, dtype=np.float32) * 0.1)
    monkeypatch.setattr(
        media,
        "transcribe_media",
        lambda *a, **kw: [
            {
                "start": 0.0,
                "end": 9.5,
                "text": "Anh là giám đốc đây, mạng yếu quá không tiện bật camera, em chuyển khoản gấp 30 triệu vào tài khoản mới này nhé.",
                "uncertain": False,
                "needs_verification": True,
            }
        ],
    )
    result = media.analyze_media(b"wav", "call.wav")
    assert result["risk_level"] == "nguy_hiem"
    assert result["risk_score"] >= 70
    assert "DEEPFAKE" in result["suggested_action"]
    assert result["analysis_breakdown"]["highlights"]
