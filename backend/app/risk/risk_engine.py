"""
Risk Engine: phân tích văn bản trích từ ảnh (hoặc nhập trực tiếp) để tính risk score
và sinh giải thích. Bản này dùng rule-based (từ khóa + regex) để CHẠY ĐƯỢC NGAY
và tự giải thích rõ ràng — đây cũng là baseline hợp lý để so sánh khi sau này
thay bằng model ML (vd fine-tune PhoBERT) mà không đổi kiến trúc hệ thống.
"""
import re
import unicodedata
import time
from dataclasses import dataclass, field
from typing import List, Dict
from backend.app.risk.text_normalizer import normalize_for_scam_detection


# Từ điển từ khóa lừa đảo phổ biến tiếng Việt, nhóm theo loại + trọng số.
# Trong thực tế nên load từ bảng scam_keywords trong MySQL thay vì hardcode,
# để admin có thể cập nhật từ dashboard mà không cần deploy lại code.
SCAM_KEYWORDS: Dict[str, List[tuple]] = {
    "impersonation": [
        ("bộ công an", 25),
        ("công an", 20),
        ("viện kiểm sát", 25),
        ("tòa án", 25),
        ("cơ quan điều tra", 25),
        ("cơ quan công an", 25),
        ("lệnh bắt", 25),
        ("truy nã", 25),
        ("phạt nguội", 20),
        ("cục thuế", 18),
        ("đại diện ngân hàng", 15),
        ("nợ xấu", 15),
    ],
    "phishing": [
        ("mã otp", 25),
        ("mật khẩu", 20),
        ("số thẻ", 15),
        ("mã cvv", 20),
        ("khóa tài khoản", 20),
        ("tài khoản bị khóa", 20),
        ("phong tỏa tài khoản", 25),
        ("chuyển khoản gấp", 20),
        ("chuyển tiền gấp", 20),
        ("chuyển tiền", 12),
        ("chuyển khoản", 10),
        ("xác minh ngay", 15),
        ("đăng nhập ngay", 15),
        ("cập nhật thông tin", 12),
        ("trúng thưởng", 20),
        ("vui lòng đăng nhập", 15),
        ("xác thực tài khoản", 15),
        ("xác minh tài khoản", 15),
        ("giao dịch bất thường", 18),
        ("nghi vấn giao dịch", 18),
        ("verify you're human", 12),
        ("security check", 8),
        ("access temporarily blocked", 20),
        ("failed verification attempts", 15),
        ("account suspended", 20),
        ("contact your hosting provider", 8),
        ("continue with google", 8),
        ("continue with facebook", 8),
        ("continue with apple", 8),
        ("continue with email", 10),
        ("verify your account", 15),
        ("verify your identity", 15),
    ],
    "fake_invoice": [
        ("nộp phạt", 20),
        ("thanh toán đơn hàng", 12),
        ("hóa đơn chưa thanh toán", 15),
        ("phí vận chuyển", 10),
        ("shipper", 10),
        ("đặt cọc", 15),
        ("tất toán", 12),
    ],
    "job_scam": [
        ("làm nhiệm vụ", 22),
        ("tiền hoa hồng", 20),
        ("hoa hồng", 14),
        ("cộng tác viên", 15),
        ("tuyển nhân viên", 15),
        ("làm việc tại nhà", 14),
        ("kiếm tiền tại nhà", 22),
        ("việc nhẹ lương cao", 25),
        ("đảm bảo thu nhập", 16),
        ("lượt đăng ký cuối cùng", 16),
        ("nạp tiền", 18),
        ("nhận tiền", 10),
        ("phí dịch vụ", 12),
    ],
    "emergency_borrow_scam": [
        ("chờ ở bệnh viện", 22),
        ("làm phẫu thuật", 24),
        ("nằm viện cấp cứu", 25),
        ("bị tai nạn nhập viện", 25),
        ("cần 1 số tiền", 20),
        ("cần một số tiền", 20),
        ("gửi lời chào", 12),
    ],
    "urgent_account_threat": [
        ("ngay lập tức", 15),
        ("trong 24h", 15),
        ("trong vòng 24h", 15),
        ("trong 2 giờ", 15),
        ("bị trừ", 15),
        ("tài khoản của bạn", 10),
        ("nhấn vào", 10),
        ("dịch vụ tài chính", 10),
        ("sau 24h", 12),
        ("trong vòng 24 giờ", 15),
        ("tạm khóa", 15),
        ("bị khóa", 15),
    ],
}

_dynamic_cache = (0.0, {})


def _active_keywords() -> Dict[str, List[tuple]]:
    """Merge admin-managed rules with safe built-ins; database failure is non-fatal."""
    global _dynamic_cache
    now = time.monotonic()
    if _dynamic_cache[0] > now:
        dynamic = _dynamic_cache[1]
    else:
        dynamic: Dict[str, List[tuple]] = {}
        try:
            from backend.app.db.database import SessionLocal
            from backend.app.db.models import ScamKeyword
            db = SessionLocal()
            try:
                for row in db.query(ScamKeyword).all():
                    dynamic.setdefault(row.category, []).append((row.keyword, int(row.weight)))
            finally:
                db.close()
        except Exception:
            dynamic = {}
        _dynamic_cache = (now + 30, dynamic)
    merged = {category: list(values) for category, values in SCAM_KEYWORDS.items()}
    for category, values in dynamic.items():
        existing = {keyword for keyword, _weight in merged.get(category, [])}
        merged.setdefault(category, []).extend((keyword, weight) for keyword, weight in values if keyword not in existing)
    return merged

# Regex phát hiện URL rút gọn / đáng ngờ
SUSPICIOUS_URL_PATTERN = re.compile(
    r"(bit\.ly|tinyurl|t\.me|zalo\.me(?:/|$)|shorturl|\.xyz|\.top|\.click|\.info)",
    re.IGNORECASE,
)

# Regex phát hiện số điện thoại / số tài khoản trần trong văn bản (dấu hiệu giục chuyển tiền)
BANK_ACCOUNT_PATTERN = re.compile(r"\b\d{9,16}\b")


@dataclass
class RiskResult:
    risk_score: int
    risk_level: str  # an_toan | nghi_ngo | nguy_hiem
    scam_type: str
    highlighted_terms: List[str] = field(default_factory=list)
    explanation: str = ""
    suggested_action: str = ""


def analyze_text(text: str) -> RiskResult:
    """
    Phân tích văn bản (đã OCR hoặc nhập tay) và trả về đánh giá rủi ro đầy đủ.
    """
    if not text or not text.strip():
        return RiskResult(
            risk_score=0,
            risk_level="an_toan",
            scam_type="none",
            explanation="Không trích được văn bản từ ảnh để phân tích.",
            suggested_action="Thử tải lại ảnh rõ nét hơn.",
        )

    normalization = normalize_for_scam_detection(text)
    text_lower = normalization.cleaned_text.lower()
    normalized_text = normalization.normalized_ascii
    score = 0
    matched_terms: List[str] = []
    category_scores: Dict[str, int] = {}

    for category, keywords in _active_keywords().items():
        for keyword, weight in keywords:
            normalized_keyword = _remove_diacritics(keyword)
            if normalized_keyword in normalized_text and not _only_negated_mentions(normalized_text, normalized_keyword):
                score += weight
                matched_terms.append(keyword)
                category_scores[category] = category_scores.get(category, 0) + weight

    # A sign-in surface by itself may be legitimate. Multiple authentication
    # prompts in an uploaded screenshot are still a meaningful phishing signal,
    # especially when the browser address/domain is not available for checking.
    auth_flow_terms = [
        "continue with google", "continue with facebook", "continue with apple",
        "continue with email", "sign in", "log in", "login", "dang nhap",
        "verify your account", "verify your identity", "xac minh tai khoan",
        "xac thuc tai khoan",
    ]
    auth_flow_hits = [term for term in auth_flow_terms if term in normalized_text]
    if len(auth_flow_hits) >= 2:
        score += 12
        matched_terms.append("biểu mẫu đăng nhập/xác thực")
        category_scores["phishing"] = category_scores.get("phishing", 0) + 12

    url_matches = SUSPICIOUS_URL_PATTERN.findall(text_lower)
    if url_matches:
        score += 20
        matched_terms.extend(set(url_matches))
        category_scores["phishing"] = category_scores.get("phishing", 0) + 20

    if BANK_ACCOUNT_PATTERN.search(text) and any(
        _remove_diacritics(k) in normalized_text
        for k in ["chuyển khoản", "tài khoản", "otp"]
    ):
        score += 10
        matched_terms.append("số tài khoản/OTP kèm yêu cầu chuyển khoản")

    # Corroboration rules capture scam intent that individual keywords cannot:
    # an alleged authority requesting money, and a job requiring an upfront
    # payment.  The amount/payment cue is required to avoid flagging ordinary
    # recruitment posts or neutral mentions of public agencies.
    transfer_cues = ("chuyen tien", "chuyen khoan", "nop phat", "dong phi", "dat coc")
    impersonation_cues = ("bo cong an", "cong an", "vien kiem sat", "toa an", "co quan dieu tra", "lenh bat", "truy na", "cuc thue")
    has_close_impersonation_transfer = any(
        re.search(rf"\b{re.escape(imp)}\b[^.!?\n]{{0,260}}\b{re.escape(tr)}\b|\b{re.escape(tr)}\b[^.!?\n]{{0,260}}\b{re.escape(imp)}\b", normalized_text)
        for imp in impersonation_cues
        for tr in transfer_cues
    )
    if category_scores.get("impersonation", 0) >= 20 and has_close_impersonation_transfer:
        score += 20
        matched_terms.append("giả mạo cơ quan kèm yêu cầu chuyển tiền")
        category_scores["impersonation"] = category_scores.get("impersonation", 0) + 20

    job_cues = (
        "cong tac vien", "tuyen nhan vien", "lam nhiem vu",
        "lam viec tai nha", "kiem tien tai nha", "viec nhe luong cao",
        "tim cong viec", "hoa hong",
    )
    upfront_payment = bool(re.search(r"(?:nap|dong|chuyen|coc)\D{0,20}\d[\d\.\,]{3,}", normalized_text)) or any(
        cue in normalized_text for cue in ("nap tien", "dong phi", "dat coc", "phi dich vu")
    )
    if upfront_payment and any(cue in normalized_text for cue in job_cues):
        score += 22
        matched_terms.append("việc làm yêu cầu nộp tiền trước")
        category_scores["job_scam"] = category_scores.get("job_scam", 0) + 22

    # Unsolicited high-pay work-from-home lure funneling to personal Zalo/Telegram
    high_income_lure = bool(
        re.search(r"\b\d+\s*(?:k|nghin|ngan|tr|trieu)\b.{0,35}\b(?:moi ngay|1 ngay|moi thang|1 thang)\b", normalized_text)
        or re.search(r"\b(?:moi ngay|muc luong)\b.{0,35}\b\d+\s*(?:k|nghin|ngan|tr|trieu)\b", normalized_text)
    )
    chat_funnel = bool(re.search(r"\b(?:zalo\s*id|zalo\.me|t\.me|telegram)\b", normalized_text))
    if any(cue in normalized_text for cue in job_cues) and (high_income_lure or chat_funnel):
        bonus_job = 28 if (high_income_lure and chat_funnel) else 16
        score += bonus_job
        matched_terms.append("mồi chào việc nhẹ lương cao dẫn qua Zalo/Telegram riêng")
        category_scores["job_scam"] = category_scores.get("job_scam", 0) + bonus_job

    # Account-hijack / impersonated acquaintance urgent hospital/money-borrowing scam
    medical_or_urgent_crisis = any(
        cue in normalized_text
        for cue in ("benh vien", "phau thuat", "cap cuu", "nhap vien", "co viec gap", "xu ly giup")
    )
    money_shortage_request = bool(
        re.search(r"\b(?:thieu|muon|vay|can|chuyen giup|chuyen ho)\b[^.!?\n]{0,35}\b(?:\d+\s*(?:tr|trieu|cu|k\b)|1 so tien|mot so tien)\b", normalized_text)
    )
    if medical_or_urgent_crisis and money_shortage_request:
        score += 42
        matched_terms.append("kịch bản mượn tiền khẩn cấp (bệnh viện/việc gấp)")
        category_scores["impersonation"] = category_scores.get("impersonation", 0) + 42

    # Evasion is supporting evidence, never proof of a scam on its own.
    if score >= 20 and normalization.evasion_signals:
        score += normalization.evasion_score_bonus
    score = min(score, 100)

    if score >= 60:
        risk_level = "nguy_hiem"
    elif score >= 25:
        risk_level = "nghi_ngo"
    else:
        risk_level = "an_toan"

    scam_type = max(category_scores, key=category_scores.get) if category_scores else "none"

    explanation = _build_explanation(matched_terms, scam_type, risk_level)
    suggested_action = _build_suggested_action(risk_level, scam_type)

    return RiskResult(
        risk_score=score,
        risk_level=risk_level,
        scam_type=scam_type,
        highlighted_terms=sorted(set(matched_terms)),
        explanation=explanation,
        suggested_action=suggested_action,
    )


def _only_negated_mentions(text: str, keyword: str) -> bool:
    """Ignore a keyword only when every mention is clearly preventive/negated."""
    positions = [match.start() for match in re.finditer(re.escape(keyword), text)]
    if not positions:
        return False
    negation_cues = (
        "khong bao gio", "tuyet doi khong", "khong duoc", "khong nen",
        "khong can", "khong yeu cau", "dung ", "tranh ",
    )
    educational_cues = (
        "canh bao an toan", "canh bao lua dao", "phong tranh lua dao",
        "nhan dien lua dao", "khuyen cao",
    )
    imposter_warning_cues = ("tu xung ", "gia danh ", "mao danh ")
    for position in positions:
        sentence = re.split(r"[.!?\n]|\b(?:nhung|tuy nhien|con bay gio)\b", text[:position])[-1][-180:]
        clause = sentence.split(";")[-1]
        if re.search(r"\bneu\b[^.!?;,\n]{0,30}\bkhong\s+", clause):
            return False
        has_negation = any(cue in clause for cue in negation_cues)
        has_educational = any(cue in text[:position][-220:] for cue in educational_cues) and "khong" in sentence
        has_imposter_warning = any(cue in clause[-45:] for cue in imposter_warning_cues)
        if not (has_negation or has_educational or has_imposter_warning):
            return False
    return True


def _remove_diacritics(value: str) -> str:
    value = value.translate(str.maketrans({"đ": "d", "Đ": "D"}))
    return "".join(
        character
        for character in unicodedata.normalize("NFD", value)
        if unicodedata.category(character) != "Mn"
    )


def _build_explanation(matched_terms: List[str], scam_type: str, risk_level: str) -> str:
    if risk_level == "an_toan":
        return "Không phát hiện cụm từ thúc ép chuyển tiền, đòi mã OTP hay giả mạo tổ chức."

    terms_str = ", ".join(f"“{t}”" for t in matched_terms[:5])
    scam_type_vn = {
        "phishing": "giả mạo thu thập mật khẩu/OTP",
        "impersonation": "mạo danh cơ quan/tổ chức hoặc người quen",
        "fake_invoice": "biên lai/yêu cầu thanh toán đáng ngờ",
        "job_scam": "tuyển cộng tác viên/việc nhẹ lương cao lừa nạp tiền",
        "urgent_account_threat": "đe dọa khóa tài khoản khẩn cấp",
        "credential_theft": "dụ cung cấp mã OTP/thông tin bảo mật",
        "payment_redirection": "yêu cầu đổi tài khoản nhận tiền bất thường",
        "none": "bất thường trong câu chữ",
    }.get(scam_type, scam_type)

    return f"Phát hiện dấu hiệu {scam_type_vn} qua các chi tiết: {terms_str}."


def _build_suggested_action(risk_level: str, scam_type: str) -> str:
    if risk_level == "an_toan":
        return "Chưa thấy dấu hiệu lừa đảo; vẫn nên kiểm tra đúng tên người nhận nếu có chuyển khoản."
    if risk_level == "nghi_ngo":
        return "Tạm dừng thao tác; tự liên hệ qua số tổng đài hoặc website chính thức để xác minh trước khi bấm link hay chuyển tiền."
    if scam_type == "job_scam":
        return "Không kết bạn Zalo/Telegram lạ, không làm nhiệm vụ hưởng hoa hồng và tuyệt đối không nạp tiền cọc."
    if scam_type == "impersonation":
        return "Không chuyển tiền hay gửi CCCD/OTP; gọi trực tiếp bằng số di động đã lưu hoặc liên hệ cơ quan chính thức để kiểm chứng."
    return "Không bấm liên kết lạ, không chuyển khoản và tuyệt đối không cung cấp mã OTP, mật khẩu hay số thẻ."
