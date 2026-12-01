"""Decode and classify QR codes from uploaded images without opening their contents."""
from __future__ import annotations

from typing import Any


def _parse_emvco_tlv(payload: str) -> dict[str, str]:
    """Parse top-level EMVCo / VietQR TLV fields (2-char tag, 2-char decimal length)."""
    fields: dict[str, str] = {}
    idx = 0
    total = len(payload)
    while idx + 4 <= total:
        tag = payload[idx : idx + 2]
        length_str = payload[idx + 2 : idx + 4]
        if not length_str.isdigit():
            break
        length = int(length_str)
        value_end = idx + 4 + length
        if value_end > total:
            break
        fields[tag] = payload[idx + 4 : value_end]
        idx = value_end
    return fields


def inspect_qr_payload(raw_value: str) -> dict[str, Any]:
    """Explain a decoded QR string in plain Vietnamese (VietQR payment vs URL vs text)."""
    value = (raw_value or "").strip()
    if value.startswith("000201") and len(value) >= 20:
        tlv = _parse_emvco_tlv(value)
        is_vietqr = "A000000727" in value or "38" in tlv or "53" in tlv
        if is_vietqr:
            amount_raw = tlv.get("54", "").strip()
            merchant = tlv.get("59", "").strip()
            add_data = _parse_emvco_tlv(tlv.get("62", "")) if "62" in tlv else {}
            purpose = add_data.get("08", "").strip()
            amount_display = ""
            if amount_raw:
                try:
                    amount_num = float(amount_raw)
                    amount_display = f"{int(amount_num):,} VNĐ".replace(",", ".") if amount_num.is_integer() else f"{amount_raw} VNĐ"
                except ValueError:
                    amount_display = f"{amount_raw} VNĐ"
            details = []
            if merchant:
                details.append(f"Đơn vị/Người nhận: {merchant}")
            if amount_display:
                details.append(f"Số tiền gắn sẵn: {amount_display}")
            if purpose:
                details.append(f"Nội dung chuyển khoản: {purpose}")
            detail_suffix = f" ({' · '.join(details)})" if details else ""
            return {
                "raw": value,
                "kind": "payment_qr",
                "label_vi": "Mã QR chuyển khoản / thanh toán (VietQR)",
                "amount": amount_display,
                "receiver": merchant,
                "purpose": purpose,
                "summary": f"Đây là mã QR dùng để CHUYỂN TIỀN ĐI theo chuẩn ngân hàng VietQR{detail_suffix}.",
                "warning": (
                    "Cảnh giác: Quét mã VietQR chỉ làm bạn MẤT TIỀN chuyển đi, "
                    "tuyệt đối KHÔNG có chức năng quét mã để nhận tiền, hoàn tiền, nhận quà hay xác minh tài khoản."
                ),
            }

    lower = value.lower()
    if lower.startswith(("http://", "https://", "www.")) or (
        "." in value and " " not in value and len(value) <= 2048
    ):
        return {
            "raw": value,
            "kind": "url_qr",
            "label_vi": "Mã QR dẫn tới trang web (URL)",
            "summary": f"Mã QR tự động mở đường link: {value}",
            "warning": (
                "Kẻ gian thường ẩn link giả mạo hoặc link tải file cài đặt (.apk) bên trong mã QR "
                "để người dùng mất cảnh giác trên điện thoại. Hãy xem kỹ đánh giá tên miền trước khi truy cập."
            ),
        }

    return {
        "raw": value,
        "kind": "text_qr",
        "label_vi": "Mã QR chứa văn bản / dữ liệu",
        "summary": f"Nội dung giải mã: {value[:240]}",
        "warning": "Kiểm tra kỹ nguồn gửi trước khi làm theo hướng dẫn trong mã QR.",
    }


def describe_qr_payloads(qr_codes: list[str]) -> list[dict[str, Any]]:
    return [inspect_qr_payload(code) for code in (qr_codes or []) if code and code.strip()]


def decode_qr_codes(image_path: str) -> list[str]:
    """Return unique QR payloads found in an image; fail closed if OpenCV is absent."""
    try:
        import cv2
    except ImportError:
        return []

    image = cv2.imread(str(image_path))
    if image is None:
        return []

    detector = cv2.QRCodeDetector()
    values: list[str] = []

    def _try_decode(candidate_img) -> None:
        try:
            detected, decoded_info, _points, _straight = detector.detectAndDecodeMulti(candidate_img)
            if detected:
                values.extend(value.strip() for value in decoded_info if value and value.strip())
        except (AttributeError, cv2.error):
            pass
        if not values:
            try:
                value, _points, _straight = detector.detectAndDecode(candidate_img)
                if value and value.strip():
                    values.append(value.strip())
            except cv2.error:
                pass

    _try_decode(image)
    if not values:
        # Fallback passes for dark-mode screenshots, low-contrast bills, and small QR codes
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        _try_decode(thresh)
        if not values:
            _try_decode(cv2.bitwise_not(thresh))
        if not values and min(gray.shape[:2]) < 700:
            upscaled = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            _try_decode(upscaled)

    return list(dict.fromkeys(values))
