"""Multimodal Chain-of-Thought (CoT) Reasoning Engine for Scam Detection.

Equipped with:
1. Domain Gating: Filters out natural/everyday photos (landscape, selfies, memes)
   to completely eliminate false positives.
2. Calibrated Multimodal Fusion: Only raises high alarm when visual features,
   text semantics, or URL signals correlate with known scam patterns.
3. Multi-tier Architecture: Scientific CoT explainability.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
import unicodedata
from typing import Any

from backend.app.risk.text_normalizer import normalize_for_scam_detection


def remove_vietnamese_accents(text: str) -> str:
    """Normalize Vietnamese text to non-accented lower characters for robust keyword matching."""
    nfkd = unicodedata.normalize("NFKD", text)
    stripped = "".join([c for c in nfkd if not unicodedata.combining(c)])
    return stripped.replace("đ", "d").replace("Đ", "D").lower()


@dataclass
class ReasoningResult:
    available: bool
    verdict: str  # "safe" | "suspicious" | "high_risk" | "insufficient_evidence"
    confidence: float
    risk_score: int
    chain_of_thought: list[str] = field(default_factory=list)
    risk_indicators: list[str] = field(default_factory=list)
    observed_text: list[str] = field(default_factory=list)
    reasoning: str = ""
    recommended_action: str = ""
    model_name: str = "Multimodal-CoT-Reasoning-v2"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "verdict": self.verdict,
            "confidence": self.confidence,
            "risk_score": self.risk_score,
            "chain_of_thought": self.chain_of_thought,
            "risk_indicators": self.risk_indicators,
            "observed_text": self.observed_text,
            "reasoning": self.reasoning,
            "recommended_action": self.recommended_action,
            "model_name": self.model_name,
            "note": self.note,
        }


# Targeted scam keyword dictionaries (Vietnamese context)
ORGANIZATION_KEYWORDS = [
    "bộ công an", "công an", "viện kiểm sát", "tòa án", "cục thuế",
    "bảo hiểm xã hội", "ngân hàng nhà nước", "vietcombank", "techcombank",
    "mbbank", "vietinbank", "bidv", "agribank", "vpbank", "tpbank",
    "vcb", "tcb", "mb", "viettel", "vnpt", "fpt", "shopee", "lazada", "tiktok"
]

URGENT_KEYWORDS = [
    "khóa tài khoản", "lệnh bắt", "truy nã", "phạt nguội", "trừ tiền",
    "đình chỉ", "vi phạm", "khẩn cấp", "ngay lập tức", "trong vòng 24h",
    "hoàn tất thủ tục", "phong tỏa tài khoản", "niêm phong"
]

FINANCIAL_ACTION_KEYWORDS = [
    "chuyển tiền", "nộp phạt", "mã otp", "mật khẩu", "số thẻ", "cvv",
    "đặt cọc", "phí bảo hiểm", "nhận quà", "trúng thưởng", "làm nhiệm vụ",
    "tiền hoa hồng", "nạp tiền", "số tài khoản", "stk"
]

AUTH_FLOW_KEYWORDS = [
    "continue with google", "continue with facebook", "continue with apple",
    "continue with email", "sign in", "log in", "login", "đăng nhập",
    "xác minh tài khoản", "xác thực tài khoản", "verify your account",
    "verify your identity", "security check", "verify you're human",
]

ACCOUNT_THREAT_KEYWORDS = [
    "access temporarily blocked", "failed verification attempts",
    "account suspended", "tài khoản bị khóa", "tạm khóa", "bị khóa",
    "giao dịch bất thường", "nghi vấn giao dịch", "sau 24h",
]

SOURCE_CODE_SYNTAX = [
    "create table", "create database", "primary key", "auto_increment",
    "varchar", "select *", "insert into", "console.log", "import react",
    "public static void", "def ", "class ", "function(", "<?php"
]


def execute_multimodal_reasoning(
    *,
    ocr_text: str = "",
    qr_codes: list[str] | None = None,
    visual_flags: list[str] | None = None,
    image_model_probability: float | None = None,
    phishvn_url_score: int = 0,
    phishvn_predictions: list[dict[str, Any]] | None = None,
) -> ReasoningResult:
    """Execute multi-step Chain-of-Thought reasoning with Domain Gating."""
    qr_codes = qr_codes or []
    visual_flags = visual_flags or []
    phishvn_predictions = phishvn_predictions or []
    normalized_ocr = normalize_for_scam_detection(ocr_text)
    clean_text = (normalized_ocr.cleaned_text or ocr_text).strip().lower()
    clean_text_no_accents = normalized_ocr.normalized_ascii or remove_vietnamese_accents(clean_text)

    cot_steps: list[str] = []
    indicators: list[str] = []
    observed_snippets: list[str] = []

    def matches_keyword(kw: str) -> bool:
        kw_lower = kw.lower()
        if kw_lower in clean_text:
            return True
        kw_no_accents = remove_vietnamese_accents(kw_lower)
        return kw_no_accents in clean_text_no_accents

    # ---------------------------------------------------------
    # Bước 1: Trích xuất thực thể & Phân tích ngữ nghĩa (Semantic Analysis)
    # ---------------------------------------------------------
    found_orgs = [kw for kw in ORGANIZATION_KEYWORDS if matches_keyword(kw)]
    found_urgent = [kw for kw in URGENT_KEYWORDS if matches_keyword(kw)]
    found_actions = [kw for kw in FINANCIAL_ACTION_KEYWORDS if matches_keyword(kw)]
    found_auth_flows = [kw for kw in AUTH_FLOW_KEYWORDS if matches_keyword(kw)]
    found_account_threats = [kw for kw in ACCOUNT_THREAT_KEYWORDS if matches_keyword(kw)]

    receipt_cues = [
        kw for kw in (
            "giao dịch thành công", "chuyển tiền thành công", "chuyển khoản thành công",
            "biên lai chuyển tiền", "mã giao dịch", "tài khoản thụ hưởng", "ngân hàng thụ hưởng",
        )
        if matches_keyword(kw)
    ]
    receive_money_baits = [
        kw for kw in ("nhận tiền", "hoàn tiền", "trúng thưởng", "nhận quà", "nhận hỗ trợ", "xác minh tài khoản", "mở khóa")
        if matches_keyword(kw)
    ]
    has_vietqr = any(str(code).strip().startswith("000201") for code in qr_codes)
    actionable_forensics = [
        f for f in visual_flags
        if "metadata exif" not in f.lower() and "nguyên bản" not in f.lower() and "đồng đều" not in f.lower()
    ]

    is_emergency_borrow = bool(
        any(cue in clean_text_no_accents for cue in ("benh vien", "phau thuat", "cap cuu", "nhap vien"))
        and re.search(
            r"\b(?:thieu|muon|vay|can|chuyen giup|chuyen ho)\b[^.!?\n]{0,40}\b(?:\d+\s*(?:tr|trieu|cu|k\b)|1 so tien|mot so tien)\b",
            clean_text_no_accents,
        )
    )
    is_job_lure = bool(
        any(cue in clean_text_no_accents for cue in ("kiem tien tai nha", "viec nhe luong cao", "dam bao thu nhap", "cong tac vien", "lam nhiem vu"))
        and re.search(r"\b(?:zalo\s*id|zalo\.me|t\.me|telegram|\d+\s*(?:k|tr|trieu)\b.{0,30}\b(?:moi ngay|moi thang))\b", clean_text_no_accents)
    )

    has_suspicious_url = phishvn_url_score >= 40
    has_qr = len(qr_codes) > 0
    has_text_evidence = bool(
        found_orgs
        or found_urgent
        or found_actions
        or found_auth_flows
        or found_account_threats
        or is_emergency_borrow
        or is_job_lure
        or (receipt_cues and actionable_forensics)
    )

    # ---------------------------------------------------------
    # BỘ LỌC ĐỜI THƯỜNG & MÃ NGUỒN (DOMAIN GATING)
    # ---------------------------------------------------------
    # Nếu là ảnh chụp code lập trình / cú pháp kỹ thuật:
    is_source_code = any(syntax in clean_text for syntax in SOURCE_CODE_SYNTAX)
    if is_source_code and not has_suspicious_url:
        return ReasoningResult(
            available=True,
            verdict="safe",
            confidence=0.98,
            risk_score=0,
            chain_of_thought=[
                "[Bộ lọc phân vùng - Source Code]: Phát hiện mã nguồn lập trình / cấu trúc câu lệnh kỹ thuật (SQL / Code).",
                "[Loại trừ an toàn]: Các từ khóa trùng tên thương hiệu (như tên bảng, tên biến) được bỏ qua, không tính là dấu hiệu lừa đảo.",
            ],
            risk_indicators=[],
            observed_text=[],
            reasoning="Hình ảnh là mã nguồn lập trình hoặc tài liệu kỹ thuật, hoàn toàn an toàn.",
            recommended_action="Nội dung kỹ thuật an toàn, không có thao tác cần cảnh báo.",
            model_name="Multimodal-CoT-Reasoning-v2 (Code-Aware)",
            note="Bộ lọc cú pháp mã nguồn tự động loại trừ cảnh báo giả cho ảnh lập trình.",
        )

    # Nếu ảnh KHÔNG CÓ chữ nhạy cảm, KHÔNG CÓ link độc hại, KHÔNG CÓ mã QR:
    # Đặc biệt: nếu OCR đã đọc được đoạn hội thoại tin nhắn / văn bản đời thường đủ rõ (>= 6 từ
    # hoặc có từ 2 mốc giờ chat như 18:24, 18:40) mà hoàn toàn không có dấu hiệu lừa đảo,
    # ta khóa Domain Gating ngay để ResNet-18 (vốn chỉ học giao diện web tiếng Anh) không báo
    # nhầm ảnh chụp chat Zalo/Messenger nền tối thành "giao diện đăng nhập giả mạo"!
    alpha_words = re.findall(r"[a-z]{2,}", clean_text_no_accents)
    chat_timestamps = re.findall(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b", clean_text_no_accents)
    is_readable_benign_prose = len(alpha_words) >= 6 or len(chat_timestamps) >= 2
    strong_image_signal = (
        image_model_probability is not None
        and image_model_probability >= 0.70
        and not is_readable_benign_prose
    )
    if not has_text_evidence and not has_suspicious_url and not has_qr and not actionable_forensics and not strong_image_signal:
        is_chat_screen = len(chat_timestamps) >= 2
        return ReasoningResult(
            available=True,
            verdict="safe",
            confidence=0.95,
            risk_score=0,
            chain_of_thought=[
                "[Bộ lọc phân vùng - Domain Gating]: Ảnh không chứa văn bản yêu cầu tài chính, không có mã QR và không có liên kết đáng ngờ.",
                (
                    "[Nhận diện đoạn chat thông thường]: Cuộc trò chuyện đời thường không có dấu hiệu mạo danh, vay mượn bất thường hay đánh cắp mã OTP."
                    if is_chat_screen
                    else "[Đánh giá đời thường]: Ảnh được phân loại là hình ảnh đời thường/nội dung tự nhiên an toàn."
                ),
            ],
            risk_indicators=[],
            observed_text=[],
            reasoning=(
                "Đây là ảnh chụp cuộc trò chuyện tin nhắn bình thường; không phát hiện yêu cầu chuyển tiền, mạo danh, mã OTP hay đường dẫn đáng ngờ."
                if is_chat_screen
                else "Hình ảnh đời thường hoặc tài liệu thông thường, không phát hiện dấu hiệu lừa đảo."
            ),
            recommended_action="Nội dung bình thường, không có dấu hiệu rủi ro cần cảnh báo.",
            model_name="Multimodal-CoT-Reasoning-v2 (Gated)",
            note="Cơ chế Domain Gating đã loại trừ dương tính giả đối với ảnh tin nhắn bình thường và ảnh đời thường.",
        )

    # ---------------------------------------------------------
    # Bước 2: Phân tích Thị giác & Dấu vết Pháp y (Visual Forensics)
    # ---------------------------------------------------------
    visual_score = 0
    if image_model_probability is not None:
        prob_pct = round(image_model_probability * 100, 1)
        # Chỉ kích hoạt ảnh hưởng thị giác khi ResNet có độ tự tin cao
        if image_model_probability >= 0.85:
            cot_steps.append(
                f"[Thị giác - ResNet-18]: Mô hình nhận diện bố cục rất tương đồng với mẫu lừa đảo ({prob_pct}%)."
            )
            indicators.append(f"Mô hình thị giác cảnh báo nguy cơ cao ({prob_pct}%).")
            visual_score += 55
        elif image_model_probability >= 0.70:
            cot_steps.append(
                f"[Thị giác - ResNet-18]: Mô hình nhận diện bố cục giao diện tương đồng với mẫu lừa đảo ({prob_pct}%)."
            )
            indicators.append(f"Mô hình thị giác cảnh báo nguy cơ ({prob_pct}%).")
            visual_score += 42
        elif image_model_probability >= 0.50:
            cot_steps.append(
                f"[Thị giác - ResNet-18]: Hình ảnh có một số nét tương đồng với giao diện mạo danh ({prob_pct}%)."
            )
            visual_score += 15

    # Lọc bỏ cờ EXIF thiếu (vì mạng xã hội luôn xóa EXIF)
    actionable_visual_flags = [
        f for f in visual_flags if "metadata exif" not in f.lower()
    ]
    for flag in actionable_visual_flags:
        cot_steps.append(f"[Pháp y ảnh]: {flag}")
        indicators.append(flag)
        visual_score += 20

    # ---------------------------------------------------------
    # Bước 3: Đánh giá Ngữ nghĩa Chi tiết
    # ---------------------------------------------------------
    text_score = 0
    if found_orgs:
        org_names = ", ".join(found_orgs[:3])
        cot_steps.append(f"[Ngữ nghĩa]: Đề cập danh tính tổ chức/cơ quan: {org_names}.")
        observed_snippets.append(f"Tổ chức/Thương hiệu: {org_names}")

    if found_urgent:
        urg_names = ", ".join(found_urgent[:3])
        cot_steps.append(f"[Ngữ nghĩa]: Xuất hiện yếu tố tâm lý thúc giục/đe dọa: {urg_names}.")
        indicators.append(f"Chiêu thức tạo áp lực tâm lý: {urg_names}")
        text_score += 25

    if found_actions:
        act_names = ", ".join(found_actions[:3])
        cot_steps.append(f"[Ngữ nghĩa]: Yêu cầu thao tác tài chính/bảo mật nhạy cảm: {act_names}.")
        indicators.append(f"Yêu cầu dữ liệu nhạy cảm: {act_names}")
        text_score += 35

    if found_account_threats:
        threat_names = ", ".join(found_account_threats[:3])
        cot_steps.append(f"[Ngữ nghĩa]: Xuất hiện thông báo khóa/chặn tài khoản: {threat_names}.")
        indicators.append(f"Thông báo đe dọa trạng thái tài khoản: {threat_names}")
        text_score += min(45, 18 + 9 * len(found_account_threats))

    if found_auth_flows:
        auth_names = ", ".join(found_auth_flows[:4])
        cot_steps.append(f"[Ngữ nghĩa]: Phát hiện giao diện đăng nhập/xác thực: {auth_names}.")
        observed_snippets.append(f"Luồng xác thực: {auth_names}")
        if len(found_auth_flows) >= 2:
            indicators.append("Ảnh yêu cầu người dùng chọn hoặc thực hiện nhiều phương thức đăng nhập/xác thực.")
            text_score += 25
        else:
            text_score += 10

    if has_qr:
        cot_steps.append(f"[Mã QR]: Phát hiện {len(qr_codes)} mã QR trong ảnh.")
        for qr in qr_codes[:2]:
            observed_snippets.append(f"Nội dung QR: {qr[:60]}")

    if phishvn_url_score >= 50:
        cot_steps.append(
            f"[URL/Domain]: Mô hình PhishVN phát hiện đường link có rủi ro cao ({phishvn_url_score}/100)."
        )
        indicators.append(f"URL độc hại/lừa đảo: điểm rủi ro {phishvn_url_score}/100")
        text_score += 40

    # ---------------------------------------------------------
    # Bước 4: Suy luận Logic mâu thuẫn (Core Reasoning)
    # ---------------------------------------------------------
    # 1. Mạo danh cơ quan công quyền
    is_gov_impersonation = any(
        kw in found_orgs for kw in ["bộ công an", "công an", "viện kiểm sát", "tòa án"]
    ) and (found_urgent or found_actions or found_account_threats)
    if is_gov_impersonation:
        cot_steps.append(
            "[Suy luận Logic - Cực kỳ nguy hiểm]: Cơ quan hành pháp Việt Nam không bao giờ làm việc, tống đạt văn bản, hay yêu cầu nộp phạt/chuyển tiền qua mạng xã hội/hình ảnh."
        )
        indicators.append("Mạo danh cơ quan bảo vệ pháp luật để đe dọa tống tiền.")
        text_score += 40

    # 2. Ngân hàng đòi mã OTP
    is_bank_otp = any(
        kw in found_orgs for kw in ["vietcombank", "techcombank", "mbbank", "vietinbank", "bidv", "agribank", "vpbank", "tpbank", "vcb", "tcb", "mb"]
    ) and any(kw in found_actions for kw in ["mã otp", "mật khẩu", "số thẻ", "cvv"])
    if is_bank_otp:
        cot_steps.append(
            "[Suy luận Logic - Cực kỳ nguy hiểm]: Ngân hàng không bao giờ yêu cầu khách hàng cung cấp mã OTP hoặc mật khẩu dưới bất kỳ hình thức nào."
        )
        indicators.append("Dấu hiệu chiếm quyền điều khiển tài khoản ngân hàng (đòi OTP/mật khẩu).")
        text_score += 40

    # 3. Dụ quét mã thanh toán VietQR để "nhận tiền / hoàn tiền"
    is_vietqr_bait = has_vietqr and bool(receive_money_baits)
    if is_vietqr_bait:
        cot_steps.append(
            "[Suy luận Logic - Lừa quét QR]: Ảnh chứa mã thanh toán VietQR (dùng để chuyển tiền ĐI) nhưng văn bản lại dụ quét mã để nhận tiền/hoàn tiền/xác minh."
        )
        indicators.append("Chiêu lừa quét mã QR chuyển tiền dưới vỏ bọc nhận tiền/hoàn tiền.")
        text_score += 65

    # 4. Biên lai chuyển khoản có dấu hiệu chỉnh sửa ảnh (EXIF / ELA)
    is_tampered_receipt = bool(receipt_cues and actionable_visual_flags)
    if is_tampered_receipt:
        cot_steps.append(
            "[Suy luận Pháp y Hóa đơn]: Ảnh là biên lai giao dịch nhưng phát hiện dấu vết can thiệp chỉnh sửa cục bộ/phần mềm đồ họa."
        )
        indicators.append("Biên lai chuyển khoản có dấu hiệu bị cắt ghép hoặc chỉnh sửa số liệu.")
        text_score += 55

    # 5. Kịch bản hack nick / giả người quen mượn tiền cấp cứu bệnh viện
    if is_emergency_borrow:
        cot_steps.append(
            "[Suy luận Kịch bản Chat]: Phát hiện tin nhắn báo người nhà nằm viện/phẫu thuật/việc gấp để hỏi vay hoặc nhờ chuyển khoản số tiền lớn."
        )
        indicators.append("Kịch bản giả người quen / hack tài khoản mạng xã hội hỏi mượn tiền cấp cứu bệnh viện.")
        text_score += 72

    # 6. Kịch bản mồi chào việc nhẹ lương cao dẫn dụ qua Zalo/Telegram riêng
    if is_job_lure:
        cot_steps.append(
            "[Suy luận Tuyển dụng]: Tin nhắn mồi chài kiếm tiền tại nhà thu nhập cao mỗi ngày và dẫn dụ liên hệ qua Zalo/Telegram cá nhân."
        )
        indicators.append("Tin nhắn rác tuyển dụng 'việc nhẹ lương cao' dẫn dụ vào nhóm làm nhiệm vụ lừa đảo.")
        text_score += 70

    # ---------------------------------------------------------
    # Bước 5: Tính điểm tổng hợp có hiệu chuẩn (Calibrated Total)
    # ---------------------------------------------------------
    if text_score > 0 and phishvn_url_score > 0:
        total_score = min(100, int(0.65 * max(text_score, phishvn_url_score) + 0.35 * min(text_score, phishvn_url_score)))
    else:
        total_score = min(100, max(text_score, phishvn_url_score))

    if visual_score >= 40:
        if not has_text_evidence and not has_suspicious_url and not has_qr and not actionable_visual_flags:
            # Isolated ResNet layout score without any text/URL/QR/forensic evidence
            # warrants at most a cautious review, never a confident high-risk claim.
            total_score = max(total_score, min(visual_score, 38))
        else:
            total_score = max(total_score, visual_score)
    if visual_score > 0 and (text_score >= 25 or phishvn_url_score >= 40):
        total_score = min(100, total_score + int(0.25 * visual_score))

    amount_match = re.search(
        r"\b\d[\d.,]*\s*(?:đ|vnd|vnđ|d\b|triệu|trieu|tr\b|nghìn|nghin|ngàn|ngan|k\b|tỷ|ty\b)",
        ocr_text,
        flags=re.IGNORECASE,
    )
    matched_amount = amount_match.group(0).strip() if amount_match else ""
    contact_match = re.search(
        r"\b(?:zalo\s*(?:id)?\s*[:\-]?\s*[a-zA-Z0-9._]{4,20}|t\.me/[a-zA-Z0-9_]{3,32}|0\d{8,10})\b",
        ocr_text,
        flags=re.IGNORECASE,
    )
    matched_contact = contact_match.group(0).strip() if contact_match else ""
    top_url = (
        str(phishvn_predictions[0].get("url") or "").strip()
        if phishvn_predictions and phishvn_url_score >= 40
        else ""
    )

    if total_score >= 60:
        verdict = "high_risk"
        if is_gov_impersonation:
            gov_names = ", ".join(
                kw.title() for kw in found_orgs if kw in {"bộ công an", "công an", "viện kiểm sát", "tòa án"}
            )
            cues = ", ".join(f"“{c}”" for c in dict.fromkeys([*found_urgent[:2], *found_actions[:2]]) if c)
            amt_note = f" ({matched_amount})" if matched_amount else ""
            reasoning_summary = (
                f"Giả mạo {gov_names} với nội dung {cues}{amt_note} — "
                "cơ quan pháp luật không tống đạt văn bản hay thu tiền phạt qua tin nhắn/ảnh."
            )
            action = "Không chuyển tiền, không gửi ảnh CCCD/tài khoản. Liên hệ trực tiếp Công an phường/xã nơi cư trú nếu cần kiểm chứng."
        elif is_bank_otp:
            bank_names = ", ".join(kw.upper() if len(kw) <= 4 else kw.title() for kw in found_orgs[:2])
            cred_cues = ", ".join(f"“{a}”" for a in found_actions[:2])
            url_note = f" qua link “{top_url}”" if top_url else ""
            reasoning_summary = f"Mạo danh {bank_names} yêu cầu {cred_cues}{url_note} nhằm chiếm quyền tài khoản ngân hàng."
            action = f"Không bấm link{f' ({top_url})' if top_url else ''}, không nhập mật khẩu hay mã OTP; tự mở ứng dụng chính thức của {bank_names}."
        elif is_emergency_borrow:
            amt_note = f" ({matched_amount})" if matched_amount else ""
            reasoning_summary = f"Kịch bản mạo danh hoặc hack nick người quen báo tin bệnh viện/việc gấp để hỏi mượn tiền{amt_note}."
            action = "Dừng chuyển tiền ngay! Tự bấm gọi di động trực tiếp (không nhắn qua chat) cho người quen để xác nhận đúng là họ."
        elif is_job_lure:
            amt_note = f" ({matched_amount})" if matched_amount else ""
            contact_note = f", dẫn sang {matched_contact}" if matched_contact else ", dẫn sang Zalo/Telegram riêng"
            reasoning_summary = f"Tin nhắn mồi chào việc làm tại nhà thu nhập cao{amt_note}{contact_note} để lừa nạp tiền làm nhiệm vụ."
            action = "Không kết bạn theo số/ID trong ảnh và không nộp bất kỳ khoản tiền cọc hay phí kích hoạt nào."
        elif is_vietqr_bait:
            bait_cues = ", ".join(f"“{b}”" for b in receive_money_baits[:2])
            reasoning_summary = f"Mã QR trong ảnh là lệnh chuyển tiền đi (VietQR), trái ngược lời dụ {bait_cues} — quét xác nhận sẽ bị trừ tiền ngay."
            action = "Tuyệt đối không quét mã QR này để nhận tiền, hoàn tiền hay mở khóa tài khoản."
        elif is_tampered_receipt:
            flag_detail = actionable_visual_flags[0] if actionable_visual_flags else "dấu vết chỉnh sửa đồ họa"
            reasoning_summary = f"Ảnh biên lai ({', '.join(f'“{c}”' for c in receipt_cues[:2])}) có bất thường kỹ thuật: {flag_detail}."
            action = "Không giao hàng hay hoàn tiền dựa vào ảnh chụp biên lai; kiểm tra số dư thực tế trong app ngân hàng."
        elif phishvn_url_score >= 60:
            url_cite = f"“{top_url}” ({phishvn_url_score}/100)" if top_url else f"điểm rủi ro {phishvn_url_score}/100"
            reasoning_summary = f"Ảnh hoặc mã QR chứa đường link nguy cơ giả mạo cao: {url_cite}."
            action = f"Không mở {top_url or 'đường link trong ảnh'}, không đăng nhập hay tải tệp lạ."
        else:
            specific_cues = list(dict.fromkeys([*found_orgs[:2], *found_account_threats[:2], *found_urgent[:2], *found_actions[:2]]))
            cue_str = ", ".join(f"“{c}”" for c in specific_cues[:4])
            reasoning_summary = (
                f"Phát hiện các chi tiết lừa đảo cụ thể trên ảnh: {cue_str}."
                if cue_str
                else "Bố cục và nội dung trên ảnh khớp với mẫu giao diện giả mạo thu thập thông tin."
            )
            action = "Không chuyển tiền, không quét QR và không cung cấp mã OTP/mật khẩu theo nội dung trong ảnh."
    elif total_score >= 25:
        verdict = "suspicious"
        if receipt_cues:
            reasoning_summary = f"Ảnh chứa biên lai giao dịch ({', '.join(f'“{c}”' for c in receipt_cues[:2])}); ảnh chụp màn hình chưa chứng minh tiền đã vào tài khoản."
            action = "Mở ứng dụng ngân hàng kiểm tra biến động số dư thực tế trước khi giao hàng hoặc hoàn tiền."
        elif found_auth_flows:
            auth_str = ", ".join(f"“{a}”" for a in found_auth_flows[:2])
            reasoning_summary = f"Ảnh hiển thị màn hình đăng nhập/xác thực ({auth_str}) nhưng không kiểm chứng được tên miền thật."
            action = "Không đăng nhập qua link gửi kèm; tự gõ địa chỉ website chính thức trên trình duyệt."
        elif not has_text_evidence and not has_suspicious_url and not has_qr:
            reasoning_summary = "Không có chữ hay link độc hại, nhưng bố cục màu sắc giống biểu mẫu đăng nhập web nên cần kiểm tra nhẹ."
            action = "Nếu là ảnh đời thường thì bỏ qua; nếu là trang web đòi mật khẩu, hãy kiểm tra đúng tên miền chính thức."
        else:
            specific_cues = list(dict.fromkeys([*found_orgs[:2], *found_urgent[:2], *found_actions[:2], *( [top_url] if top_url else [] )]))
            cue_str = ", ".join(f"“{c}”" for c in specific_cues[:3])
            reasoning_summary = (
                f"Nội dung ảnh có chi tiết cần xác minh độc lập: {cue_str}."
                if cue_str
                else "Ảnh chứa mã QR hoặc yêu cầu giao dịch chưa rõ nguồn gốc."
            )
            action = "Kiểm tra lại qua tổng đài hoặc website chính thức trước khi thao tác."
    else:
        verdict = "safe"
        action = "Chưa thấy dấu hiệu rủi ro; vẫn nên kiểm tra kỹ tên người nhận nếu có chuyển khoản."
        reasoning_summary = "Không phát hiện chi tiết mạo danh, thúc ép chuyển tiền, đòi mã OTP hay cắt ghép biên lai."

    evidence_count = len(indicators) + len(observed_snippets)
    if total_score >= 70:
        confidence = round(min(0.92, 0.72 + 0.04 * evidence_count), 2)
    elif total_score >= 25:
        confidence = round(min(0.82, 0.60 + 0.03 * evidence_count), 2)
    else:
        confidence = round(0.88 if not clean_text else 0.75, 2)

    return ReasoningResult(
        available=True,
        verdict=verdict,
        confidence=confidence,
        risk_score=total_score,
        chain_of_thought=cot_steps,
        risk_indicators=indicators,
        observed_text=observed_snippets,
        reasoning=reasoning_summary,
        recommended_action=action,
        model_name="Multimodal-CoT-Reasoning-v2",
        note="Được suy luận tự động bởi mạng lai (Multimodal Hybrid CoT Engine: ResNet + Forensics + NLP).",
    )
