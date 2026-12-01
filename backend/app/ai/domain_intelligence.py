"""Offline domain intelligence; never connects to or opens submitted URLs."""
from __future__ import annotations

import ipaddress
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit


OFFICIAL_BRAND_DOMAINS: dict[str, tuple[str, ...]] = {
    "vietcombank": ("vietcombank.com.vn",),
    "vietinbank": ("vietinbank.vn",),
    "bidv": ("bidv.com.vn",),
    "agribank": ("agribank.com.vn",),
    "techcombank": ("techcombank.com.vn",),
    "mbbank": ("mbbank.com.vn",),
    "vpbank": ("vpbank.com.vn",),
    "tpbank": ("tpbank.vn",),
    "sacombank": ("sacombank.com.vn",),
    "acb": ("acb.com.vn",),
    "hdbank": ("hdbank.com.vn",),
    "vib": ("vib.com.vn",),
    "shb": ("shb.com.vn",),
    "msb": ("msb.com.vn",),
    "lpbank": ("lpbank.com.vn",),
    "seabank": ("seabank.com.vn",),
    "momo": ("momo.vn",),
    "zalopay": ("zalopay.vn",),
    "vnpay": ("vnpay.vn",),
    "viettelpost": ("viettelpost.com.vn",),
    "viettel": ("viettel.com.vn", "vietteltelecom.vn", "viettelpost.com.vn"),
    "vnpt": ("vnpt.com.vn",),
    "vneid": ("vneid.gov.vn",),
    "dichvucong": ("dichvucong.gov.vn",),
    "bocongan": ("bocongan.gov.vn", "mps.gov.vn"),
    "baohiemxahoi": ("baohiemxahoi.gov.vn",),
    "thuedientu": ("gdt.gov.vn",),
    "shopee": ("shopee.vn", "shopee.com"),
    "lazada": ("lazada.vn", "lazada.com"),
    "tiki": ("tiki.vn",),
    "tiktok": ("tiktok.com",),
    "facebook": ("facebook.com", "fb.com"),
    "google": ("google.com", "google.com.vn"),
    "microsoft": ("microsoft.com", "live.com", "office.com"),
    "apple": ("apple.com", "icloud.com"),
    "netflix": ("netflix.com",),
    "paypal": ("paypal.com",),
    "amazon": ("amazon.com",),
    "adobe": ("adobe.com",),
    "telegram": ("telegram.org", "t.me"),
}
BRANDS = tuple(OFFICIAL_BRAND_DOMAINS.keys())
RISKY_TLDS = {
    "zip", "mov", "top", "click", "work", "support", "country", "gq", "tk",
    "ml", "cf", "xyz", "vip", "icu", "cyou", "buzz", "monster", "sbs", "cfd",
    "rest", "fit", "loan", "win", "bid", "online", "site", "live", "shop", "fun", "club",
}
SHORTENER_DOMAINS = {
    "bit.ly", "tinyurl.com", "t.co", "shorturl.at", "cutt.ly", "is.gd",
    "rb.gy", "ow.ly", "rebrand.ly", "tiny.cc", "s.id", "bom.so", "by.tn",
}
SOCIAL_INVITE_DOMAINS = {"t.me", "zalo.me"}
MULTI_PART_SUFFIXES = {
    "com.vn", "net.vn", "org.vn", "gov.vn", "edu.vn", "int.vn", "ac.vn",
    "biz.vn", "info.vn", "name.vn", "pro.vn", "health.vn",
    "co.uk", "org.uk", "com.au", "co.jp", "com.sg",
}
# Verified official domains & strictly regulated Vietnamese national suffixes (.gov.vn / .edu.vn).
# This only suppresses isolated local-model false alarms; Google Safe Browsing matches and
# dangerous executable/APK links or external credential collectors still trigger warnings.
TRUSTED_DOMAINS = {
    *{domain for domains in OFFICIAL_BRAND_DOMAINS.values() for domain in domains if domain not in SOCIAL_INVITE_DOMAINS},
    # Major Vietnamese official portals & accredited news agencies
    "chinhphu.vn", "cand.com.vn", "vtv.vn", "vov.vn", "nhandan.vn", "qdnd.vn",
    "vietnamplus.vn", "baochinhphu.vn", "vnexpress.net", "tuoitre.vn",
    "thanhnien.vn", "dantri.com.vn", "vietnamnet.vn", "laodong.vn", "baomoi.com",
    "znews.vn", "zingnews.vn", "tienphong.vn", "nld.com.vn", "plo.vn",
    "sggp.org.vn", "kenh14.vn", "cafef.vn", "cafebiz.vn", "24h.com.vn", "soha.vn",
    "tinhte.vn",
    # Major retail, telecom & global platforms
    "shp.ee", "sendo.vn", "thegioididong.com", "dienmayxanh.com", "fptshop.com.vn",
    "cellphones.com.vn", "youtube.com", "youtu.be", "fb.watch", "messenger.com",
    "instagram.com", "threads.net", "github.com", "python.org", "wikipedia.org",
    "zalo.vn", "fpt.vn", "evn.com.vn",
}
DANGEROUS_DOWNLOAD_EXT_RE = re.compile(r"\.(?:apk|exe|scr|msi|bat|cmd|vbs|ps1|jar|iso)(?:$|[?#])", re.IGNORECASE)
LOOKALIKE_TRANSLATION = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "8": "b",
})


@dataclass
class DomainFinding:
    url: str
    host: str
    score: int
    level: str
    registered_domain: str = ""
    trusted: bool = False
    impersonated_brand: str = ""
    official_domain: str = ""
    signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _deconfuse_label(label: str) -> str:
    cleaned = label.lower().replace("rn", "m").replace("vv", "w")
    return cleaned.translate(LOOKALIKE_TRANSLATION)


def _levenshtein_le_one(left: str, right: str) -> bool:
    if left == right:
        return True
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        diffs = [idx for idx, (a, b) in enumerate(zip(left, right)) if a != b]
        if len(diffs) == 1:
            return True
        if len(diffs) == 2 and diffs[1] == diffs[0] + 1:
            i = diffs[0]
            return left[i] == right[i + 1] and left[i + 1] == right[i]
        return False
    longer, shorter = (left, right) if len(left) > len(right) else (right, left)
    i = j = diffs = 0
    while i < len(longer) and j < len(shorter):
        if longer[i] == shorter[j]:
            i += 1
            j += 1
        else:
            diffs += 1
            if diffs > 1:
                return False
            i += 1
    return True


def _detect_brand_impersonation(host: str, registered_domain: str, domain_name: str) -> tuple[str, str, str, int]:
    """Return (brand, official_domain, reason_vi, score_delta) if host mimics an official brand."""
    if host.startswith("xn--") or ".xn--" in host:
        # Punycode is already scored separately and calibrated to 'review' unless other signals confirm abuse.
        return "", "", "", 0

    compact_name = domain_name.replace("-", "")
    deconfused_name = _deconfuse_label(compact_name)

    for brand, official_domains in OFFICIAL_BRAND_DOMAINS.items():
        if any(host == official or host.endswith(f".{official}") for official in official_domains):
            continue
        primary_official = official_domains[0]
        if brand in host and len(brand) >= 4:
            if brand == "acb" or (len(brand) <= 4 and not re.search(rf"(?:^|[.\-]){re.escape(brand)}(?:$|[.\-\d])", host)):
                continue
            return (
                brand,
                primary_official,
                f"Tên miền mạo danh thương hiệu “{brand}” (trang chính thức là {primary_official})",
                32,
            )
        if len(brand) >= 5 and deconfused_name != compact_name and brand in deconfused_name:
            return (
                brand,
                primary_official,
                f"Tên miền cố tình viết nhái “{brand}” bằng ký tự gần giống ({registered_domain} nhái theo {primary_official})",
                56,
            )
        if len(brand) >= 6 and compact_name != brand and _levenshtein_le_one(compact_name, brand):
            return (
                brand,
                primary_official,
                f"Tên miền sai khác 1 ký tự rất giống “{brand}” ({registered_domain} nhái theo {primary_official})",
                56,
            )
        if len(brand) >= 6 and deconfused_name != brand and _levenshtein_le_one(deconfused_name, brand):
            return (
                brand,
                primary_official,
                f"Tên miền giả dạng mặt chữ của “{brand}” ({registered_domain} nhái theo {primary_official})",
                56,
            )
    return "", "", "", 0


def _entropy(value: str) -> float:
    if not value:
        return 0.0
    counts = Counter(value)
    return -sum((count / len(value)) * math.log2(count / len(value)) for count in counts.values())


def _registered_domain(host: str) -> tuple[str, str, int]:
    labels = host.split(".")
    suffix_size = 2 if len(labels) >= 3 and ".".join(labels[-2:]) in MULTI_PART_SUFFIXES else 1
    if len(labels) <= suffix_size:
        return host, labels[0], 0
    name_index = len(labels) - suffix_size - 1
    return ".".join(labels[name_index:]), labels[name_index], name_index


def inspect_url(value: str) -> DomainFinding | None:
    candidate = value.strip()
    if not candidate:
        return None
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    try:
        parsed = urlsplit(candidate)
        host = (parsed.hostname or "").strip(".").lower()
    except ValueError:
        return None
    if not host:
        return None

    score = 0
    signals: list[str] = []
    is_ip = False
    try:
        ipaddress.ip_address(host)
        is_ip = True
        score += 35
        signals.append("URL dùng địa chỉ IP thay cho tên miền")
    except ValueError:
        pass
    if host.startswith("xn--") or ".xn--" in host:
        score += 32
        signals.append("Tên miền dùng Punycode, có thể chứa ký tự giả mạo")
    labels = host.split(".")
    registered_hint, name, subdomain_count = _registered_domain(host) if not is_ip else (host, host, 0)
    is_regulated_vn_org = (
        not is_ip
        and (registered_hint.endswith(".gov.vn") or registered_hint.endswith(".edu.vn"))
        and "xn--" not in host
    )
    trusted = (registered_hint in TRUSTED_DOMAINS or is_regulated_vn_org) and "@" not in parsed.netloc
    tld = labels[-1]
    if subdomain_count > 2:
        score += min(20, (subdomain_count - 2) * 5)
        signals.append("Tên miền có nhiều lớp tên miền phụ (subdomain) dễ gây nhầm lẫn")
    if registered_hint in SHORTENER_DOMAINS:
        score += 28
        signals.append("Đường link rút gọn đang che giấu địa chỉ trang web đích thực sự")
    if registered_hint in SOCIAL_INVITE_DOMAINS and parsed.path.strip("/"):
        score += 18
        signals.append("Đường link dẫn thẳng vào tài khoản/nhóm chat cá nhân, không phải cổng hỗ trợ chính thức")
    if name.count("-") >= 2 or host.count("-") >= 3:
        score += 14
        signals.append("Tên miền ghép nhiều dấu gạch nối bất thường")
    if tld in RISKY_TLDS:
        score += 16
        signals.append(f"Đuôi tên miền .{tld} giá rẻ thường bị lợi dụng tạo web giả mạo")
    if parsed.scheme != "https":
        score += 8
        signals.append("Kết nối HTTP không mã hóa bảo mật (thiếu ổ khóa HTTPS)")
    if "@" in parsed.netloc:
        score += 28
        signals.append("URL chứa ký tự @ đánh lừa người nhìn về tên miền thật")
    if len(host) > 45:
        score += 10
        signals.append("Tên miền dài bất thường")
    if _entropy(name.replace("-", "")) > 3.75 and len(name) >= 12:
        score += 12
        signals.append("Tên miền gồm chuỗi ký tự ngẫu nhiên khó đọc")

    # Fake government domain patterns like dichvucong-gov.vn, vneid-gov.com, chinhphu-vn.top
    if not is_regulated_vn_org and re.search(r"(?:^|[.\-])(?:gov|chinhphu|bocongan|dichvucong|vneid)(?:$|[.\-\d])", host):
        score += 36
        signals.append("Tên miền giả danh cổng cơ quan nhà nước nhưng KHÔNG có đuôi .gov.vn chính thống")

    if DANGEROUS_DOWNLOAD_EXT_RE.search(parsed.path or ""):
        score += 68
        signals.append("Đường link tải trực tiếp file cài đặt ứng dụng (.apk/.exe) ngoài kho ứng dụng chính thức — nguy cơ cao chứa mã độc chiếm quyền điện thoại")

    impersonated_brand, official_domain, brand_signal, brand_delta = _detect_brand_impersonation(
        host, registered_hint, name
    )
    if impersonated_brand:
        score += brand_delta
        signals.append(brand_signal)

    suspicious_brand_context = re.search(
        r"(?:login|signin|verify|secure|account|otp|payment|wallet|update|shop|seller|xac-?minh|dang-?nhap|nhan-?tien|hoan-?tien|nhan-?qua|trung-?thuong|voucher|cap-?nhat|khoa-?the)",
        f"{name} {parsed.path.lower()}",
    )
    if impersonated_brand and suspicious_brand_context:
        score += 26
        signals.append("Kết hợp tên thương hiệu giả mạo với trang đăng nhập, xác minh OTP hoặc thanh toán")

    if trusted and not DANGEROUS_DOWNLOAD_EXT_RE.search(parsed.path or "") and parsed.scheme == "https" and "@" not in parsed.netloc:
        score = 0
        signals = [
            "Tên miền thuộc cổng cơ quan nhà nước (.gov.vn) hoặc cơ sở giáo dục (.edu.vn) tại Việt Nam"
            if is_regulated_vn_org and registered_hint not in TRUSTED_DOMAINS
            else f"Tên miền chính thức đã xác nhận ({registered_hint})"
        ]
    score = min(score, 100)
    level = "high" if score >= 50 else "review" if score >= 20 else "low"
    return DomainFinding(
        value,
        host,
        score,
        level,
        registered_hint,
        trusted,
        impersonated_brand,
        official_domain,
        signals,
    )


def inspect_urls(urls: list[str]) -> list[dict]:
    findings = []
    seen = set()
    for value in urls[:50]:
        finding = inspect_url(value)
        if finding and finding.host not in seen:
            findings.append(finding.to_dict())
            seen.add(finding.host)
    return findings
