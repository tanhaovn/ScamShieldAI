"""Adversarial & evasion-resistant Vietnamese text normalizer.

Handles obfuscations commonly used in Vietnamese scam messages to evade keyword
filters while avoiding false positives on everyday Vietnamese prose:
- Zero-width / invisible Unicode characters
- Cyrillic / Greek homoglyphs mixed with Latin script
- Character-separated words (e.g. ``c.h.u.y.ể.n``, ``m-a o-t-p``)
- Leetspeak substitutions inside alphabetic tokens (e.g. ``0tp``, ``c0ng an``, ``m4t kh4u``)
- Unambiguous Vietnamese scam/banking abbreviations & teencode
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata


ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
URL_SPAN_RE = re.compile(r"(?i)(?:https?://|www\.)\S+")

HOMOGLYPH_MAP = str.maketrans({
    "а": "a", "А": "A",
    "е": "e", "Е": "E",
    "і": "i", "І": "I",
    "о": "o", "О": "O",
    "р": "p", "Р": "P",
    "с": "c", "С": "C",
    "у": "y", "У": "Y",
    "х": "x", "Х": "X",
    "ɑ": "a", "ο": "o", "ν": "v", "τ": "t", "κ": "k",
})

# Dotted/dashed/underscored single-character obfuscation: c.h.u.y.ể.n, o-t-p, 0-T-P, t_a_i
PUNCT_SPLIT_WORD_RE = re.compile(
    r"(?<![^\W_])(?:[^\W_][\.\-_~*+|/\\]){2,}[^\W_](?![^\W_])",
    re.UNICODE,
)

# Space-separated single letters of length >= 4: "c h u y e n", "k h o a n"
SPACE_SPLIT_WORD_RE = re.compile(
    r"(?<![^\W\d_])(?:[^\W\d_]\s+){3,}[^\W\d_](?![^\W\d_])",
    re.UNICODE,
)

LEET_CHAR_MAP = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "@": "a",
    "$": "s",
})

# Tokens that legitimately mix letters and digits and must NOT be treated as leetspeak
# (e.g. U17, U23, C1SE.06, iPhone15, Win11, 428E72, FT26335, 24h, MP4, H264, COVID19)
SAFE_ALPHANUM_RE = re.compile(
    r"^(?:\d+[a-z]+|\d+h\d*|[a-z]{1,8}\d+[a-z0-9.]*|\d+[a-z]+\d+|ipv[46]|mp[34]|h264|utf8|base64)$",
    re.IGNORECASE,
)
LEET_TARGET_WORDS = {
    "otp", "ma", "cong", "khoa", "tai", "khoan", "mat", "khau", "chuyen", "tien",
    "ngan", "hang", "thong", "bao", "lenh", "bat", "phat", "xac", "minh",
    "thuc", "nap", "hoa", "hong", "viec", "lam", "nhiem", "the", "cvv", "giam",
}

# Multi-word & single-token unambiguous Vietnamese scam/teencode normalizations
# Applied AFTER diacritic removal so both accented and unaccented forms match cleanly.
PHRASE_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bkong\s+an\b"), "cong an"),
    (re.compile(r"\bk0ng\s+an\b"), "cong an"),
    (re.compile(r"\bbca\b"), "bo cong an"),
    (re.compile(r"\bvks\b"), "vien kiem sat"),
    (re.compile(r"\bvksnd\b"), "vien kiem sat nhan dan"),
    (re.compile(r"\btand\b"), "toa an nhan dan"),
    (re.compile(r"\bctv\b"), "cong tac vien"),
    (re.compile(r"\bstk\b"), "so tai khoan"),
    (re.compile(r"\bmst\b"), "ma so thue"),
    (re.compile(r"\bck\b"), "chuyen khoan"),
    (re.compile(r"\bmk\b"), "mat khau"),
    (re.compile(r"\btk\s+ngan\s+hang\b"), "tai khoan ngan hang"),
    (re.compile(r"\bkhoa\s+tk\b"), "khoa tai khoan"),
    (re.compile(r"\bxac\s+minh\s+tk\b"), "xac minh tai khoan"),
    (re.compile(r"\bxac\s+thuc\s+tk\b"), "xac thuc tai khoan"),
    (re.compile(r"\btk\s+bi\s+khoa\b"), "tai khoan bi khoa"),
    (re.compile(r"\bchuyen\s+tien\s+gap\b"), "chuyen tien gap"),
    (re.compile(r"\bko\b"), "khong"),
    (re.compile(r"\bkhg\b"), "khong"),
    (re.compile(r"\bhok\b"), "khong"),
    (re.compile(r"\bdc\b"), "duoc"),
    (re.compile(r"\bng\s+hang\b"), "ngan hang"),
    (re.compile(r"\bnv\s+online\b"), "nhiem vu online"),
    (re.compile(r"\blam\s+nv\b"), "lam nhiem vu"),
    (re.compile(r"\bdag\b"), "dang"),
    (re.compile(r"\bphau\s+thuat\b"), "phau thuat"),
)

# Common Tesseract Vietnamese OCR misreads & concatenated words on low-res screenshots.
# Applied silently (does NOT trigger deliberate evasion bonus).
OCR_RECOVERY_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bbocongan\b"), "bo cong an"),
    (re.compile(r"\bcuc\s+oanh\s+sat\b"), "cuc canh sat"),
    (re.compile(r"\bcuc\s+canhsat\b"), "cuc canh sat"),
    (re.compile(r"\bhinh\s*su\b"), "hinh su"),
    (re.compile(r"\blenh\s+eat\s+tam\s+giam\b"), "lenh bat tam giam"),
    (re.compile(r"\bvaphat\s+nguoi\b"), "va phat nguoi"),
    (re.compile(r"\bduong\s+day\s+ua\s+tien\b"), "duong day rua tien"),
    (re.compile(r"\b(?:wietcombank|vieleombank|vietconbank)\b"), "vietcombank"),
    (re.compile(r"\bgiaodich\b"), "giao dich"),
    (re.compile(r"\bbat\s+thuiong\b"), "bat thuong"),
    (re.compile(r"\bbi\s+am\s+khoa\b"), "bi tam khoa"),
    (re.compile(r"\baccount\s+has\s+been\s+suspended\b"), "account suspended"),
    (re.compile(r"\bhosting_provider\b"), "hosting provider"),
)


@dataclass
class NormalizedTextResult:
    original_text: str
    cleaned_text: str
    normalized_ascii: str
    evasion_signals: list[str] = field(default_factory=list)
    abbreviations_expanded: list[str] = field(default_factory=list)
    evasion_score_bonus: int = 0


def remove_vietnamese_diacritics(value: str) -> str:
    value = value.translate(str.maketrans({"đ": "d", "Đ": "D"}))
    return "".join(
        ch
        for ch in unicodedata.normalize("NFD", value)
        if unicodedata.category(ch) != "Mn"
    )


def _strip_urls(text: str) -> tuple[str, list[tuple[str, str]]]:
    placeholders: list[tuple[str, str]] = []

    def _replace(match: re.Match[str]) -> str:
        key = f"__URL_PLACEHOLDER_{len(placeholders)}__"
        placeholders.append((key, match.group(0)))
        return key

    return URL_SPAN_RE.sub(_replace, text), placeholders


def _restore_urls(text: str, placeholders: list[tuple[str, str]]) -> str:
    for key, url in placeholders:
        text = text.replace(key.lower(), url.lower()).replace(key, url)
    return text


def _collapse_punct_split(match: re.Match[str]) -> str:
    raw = match.group(0)
    return re.sub(r"[\.\-_~*+|/\\]+", "", raw)


def _collapse_space_split(match: re.Match[str]) -> str:
    return re.sub(r"\s+", "", match.group(0))


def _deleet_tokens(text: str) -> tuple[str, int]:
    """Decode leetspeak inside mixed alphanumeric tokens outside URLs."""
    leet_count = 0
    out_tokens: list[str] = []
    for token in re.split(r"(\s+)", text):
        if not token or token.isspace() or token.startswith("__url_placeholder_"):
            out_tokens.append(token)
            continue
        stripped = token.strip(".,;:!?()[]{}\"'")
        has_alpha = any(ch.isalpha() for ch in stripped)
        has_leet_symbol = any(ch in "013457@$" for ch in stripped)
        if has_alpha and has_leet_symbol and len(stripped) >= 2:
            converted = token.translate(LEET_CHAR_MAP)
            converted_ascii = remove_vietnamese_diacritics(converted.strip(".,;:!?()[]{}\"'").lower())
            is_known_scam_leet = converted_ascii in LEET_TARGET_WORDS
            if converted != token and (
                is_known_scam_leet
                or (len(stripped) >= 3 and not SAFE_ALPHANUM_RE.match(stripped) and any(sym in stripped for sym in "@$"))
            ):
                leet_count += 1
                out_tokens.append(converted)
                continue
        out_tokens.append(token)
    return "".join(out_tokens), leet_count


def normalize_for_scam_detection(text: str) -> NormalizedTextResult:
    """Normalize Vietnamese text against evasion tricks while preserving URLs."""
    if not text or not text.strip():
        return NormalizedTextResult(
            original_text=text or "",
            cleaned_text="",
            normalized_ascii="",
        )

    evasion_signals: list[str] = []
    abbreviations: list[str] = []
    working = text

    if ZERO_WIDTH_RE.search(working):
        working = ZERO_WIDTH_RE.sub("", working)
        evasion_signals.append("Chứa ký tự ẩn (zero-width) thường dùng để né bộ lọc từ khóa")

    masked, url_placeholders = _strip_urls(working)

    homoglyph_converted = masked.translate(HOMOGLYPH_MAP)
    if homoglyph_converted != masked:
        masked = homoglyph_converted
        evasion_signals.append("Trộn bảng chữ cái đồng hình Unicode (homoglyph) để giả dạng mặt chữ")

    punct_collapsed = PUNCT_SPLIT_WORD_RE.sub(_collapse_punct_split, masked)
    punct_collapsed = re.sub(r'\bm[.\-_]a(?=\s+otp\b)', 'ma', punct_collapsed, flags=re.IGNORECASE)
    if punct_collapsed != masked:
        masked = punct_collapsed
        evasion_signals.append("Chèn ký tự ngắt giữa các chữ cái (vd: c.h.u.y.ể.n / o-t-p) nhằm né kiểm duyệt")

    space_collapsed = SPACE_SPLIT_WORD_RE.sub(_collapse_space_split, masked)
    if space_collapsed != masked:
        masked = space_collapsed
        evasion_signals.append("Tách rời từng chữ cái bằng khoảng trắng bất thường")

    lowered = masked.lower()
    deleeted, leet_hits = _deleet_tokens(lowered)
    if leet_hits > 0:
        lowered = deleeted
        evasion_signals.append(f"Thay chữ cái bằng số/ký hiệu kiểu leetspeak ({leet_hits} cụm)")

    # Collapse repeated characters >= 3 down to 1 inside words (e.g. "ngayyy", "gấppp")
    lowered = re.sub(r"([^\W\d_])\1{2,}", r"\1", lowered, flags=re.UNICODE)

    ascii_text = remove_vietnamese_diacritics(lowered)

    for ocr_pattern, ocr_replacement in OCR_RECOVERY_REPLACEMENTS:
        if ocr_pattern.search(ascii_text):
            ascii_text = ocr_pattern.sub(ocr_replacement, ascii_text)

    for pattern, replacement in PHRASE_REPLACEMENTS:
        if pattern.search(ascii_text):
            ascii_text = pattern.sub(replacement, ascii_text)
            if replacement not in ("khong", "duoc"):
                abbreviations.append(replacement)

    cleaned_restored = _restore_urls(lowered, url_placeholders)
    ascii_restored = _restore_urls(ascii_text, url_placeholders)
    ascii_restored = re.sub(r"\s+", " ", ascii_restored).strip()

    # Evasion bonus applies only when deliberate obfuscation (zero-width, homoglyph,
    # char-splitting, leetspeak) is observed. Plain shorthand ("ck", "ko") gets 0 bonus.
    bonus = min(18, len(evasion_signals) * 8)

    return NormalizedTextResult(
        original_text=text,
        cleaned_text=cleaned_restored,
        normalized_ascii=ascii_restored,
        evasion_signals=evasion_signals,
        abbreviations_expanded=sorted(set(abbreviations)),
        evasion_score_bonus=bonus,
    )
