"""Build a user-facing, structured explanation from all analysis layers."""
from __future__ import annotations

from typing import Any


LEVEL_LABELS = {
    "an_toan": "An toàn tương đối",
    "nghi_ngo": "Cần kiểm tra thêm",
    "nguy_hiem": "Nguy hiểm",
}


def _score_status(score: int) -> tuple[str, str]:
    if score >= 60:
        return "danger", "Nguy hiểm"
    if score >= 25:
        return "warning", "Nghi ngờ"
    return "safe", "Rủi ro thấp"


def _component(key: str, title: str, score: int, summary: str, findings: list[str]) -> dict[str, Any]:
    status, status_label = _score_status(score)
    return {
        "key": key,
        "title": title,
        "score": score,
        "status": status,
        "status_label": status_label,
        "summary": summary,
        "findings": findings,
    }


def build_analysis_explanation(
    *,
    extracted_text: str,
    text_result: Any,
    phishvn_result: Any,
    visual_result: Any,
    image_model_result: Any,
    image_model_score: int,
    vlm_result: Any = None,
    combined_score: int,
    combined_level: str,
    include_visual: bool = True,
    safe_browsing_result: Any = None,
    phishvn_display_score: int | None = None,
    domain_intelligence: list[dict[str, Any]] | None = None,
    qr_details: list[dict[str, Any]] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Return a readable plain-text explanation and a structured UI payload."""
    components: list[dict[str, Any]] = []
    highlights: list[dict[str, str]] = []
    content_label = "Nội dung chữ trong ảnh (OCR)" if include_visual else "Nội dung văn bản"
    scam_type_labels = {
        "phishing": "giả mạo để đánh cắp mật khẩu / mã OTP",
        "phishing_url": "đường link giả mạo trang web",
        "verified_unsafe_url": "trang web độc hại đã nằm trong danh sách cảnh báo",
        "impersonation": "mạo danh cơ quan, tổ chức hoặc người quen",
        "fake_invoice": "hóa đơn, biên lai hoặc yêu cầu thanh toán đáng ngờ",
        "job_scam": "lừa đảo tuyển cộng tác viên, làm nhiệm vụ nạp tiền",
        "urgent_account_threat": "đe dọa khóa tài khoản khẩn cấp để gây hoang mang",
        "payment_redirection": "yêu cầu đổi tài khoản nhận tiền bất thường",
        "credential_theft": "yêu cầu cung cấp mã OTP hoặc thông tin bảo mật",
    }

    if not extracted_text.strip():
        text_summary = (
            "Không nhận diện được chữ rõ ràng trên ảnh."
            if include_visual
            else "Chưa có nội dung văn bản để phân tích."
        )
        text_findings = (
            ["Nếu đây là ảnh chụp tin nhắn/hóa đơn bị mờ, hãy chụp thẳng và rõ nét hơn."]
            if include_visual
            else ["Hãy nhập thêm nội dung để hệ thống kiểm tra chính xác hơn."]
        )
    elif text_result.highlighted_terms:
        terms = ", ".join(f"“{t}”" for t in text_result.highlighted_terms[:6])
        readable_type = scam_type_labels.get(text_result.scam_type, "nội dung đáng ngờ")
        text_summary = (
            f"Khớp kịch bản {readable_type} ({len(text_result.highlighted_terms)} chi tiết)."
            if text_result.scam_type != "none"
            else f"Phát hiện {len(text_result.highlighted_terms)} cụm từ cần kiểm tra."
        )
        text_findings = [f"Chi tiết phát hiện: {terms}."]
        if text_result.scam_type != "none" and int(text_result.risk_score) >= 25:
            highlights.append({
                "title": f"Từ ngữ lừa đảo ({readable_type})",
                "detail": f"Xuất hiện: {terms}.",
                "severity": "danger" if int(text_result.risk_score) >= 60 else "warning",
            })
    else:
        text_summary = f"{content_label} không có cụm từ thúc ép chuyển tiền hay đòi mã OTP."
        text_findings = ["Không khớp mẫu câu lừa đảo đã biết."]
    components.append(
        _component(
            "text",
            "Nội dung văn bản",
            int(text_result.risk_score),
            text_summary,
            text_findings,
        )
    )

    if safe_browsing_result and safe_browsing_result.matches:
        threat_labels = sorted(
            {
                label
                for match in safe_browsing_result.matches
                for label in match.threat_labels
            }
        )
        matched_urls = [match.url for match in safe_browsing_result.matches if match.url]
        safe_browsing_findings = [
            f"Loại đe dọa: {', '.join(threat_labels) or 'URL nguy hiểm đã biết'}.",
            "Nguồn đối chiếu: Google Safe Browsing v5.",
            "Kết quả không bảo đảm phát hiện được mọi URL nguy hiểm mới xuất hiện.",
        ]
        if matched_urls:
            safe_browsing_findings.insert(0, f"URL khớp danh sách: {', '.join(matched_urls[:3])}.")
        components.append(
            _component(
                "google_safe_browsing",
                "Đối chiếu Google Safe Browsing",
                int(safe_browsing_result.risk_score),
                "Google trả về kết quả khớp với danh sách tài nguyên web nguy hiểm đã biết.",
                safe_browsing_findings,
            )
        )

    effective_url_score = int(
        phishvn_display_score if phishvn_display_score is not None else phishvn_result.risk_score
    )
    if phishvn_result.predictions:
        top_url = phishvn_result.predictions[0]
        if effective_url_score >= 25:
            url_summary = (
                f"Phát hiện {len(phishvn_result.predictions)} đường link cần chú ý; "
                f"đáng ngờ nhất là {top_url.url}."
            )
            url_findings = [
                f"Mức độ đáng ngờ của {top_url.url}: {top_url.probability * 100:.1f}%."
            ]
            url_findings.extend(top_url.suspicious_signals)
            explicit_signals = [
                sig for sig in top_url.suspicious_signals
                if not sig.startswith("cấu trúc quan sát được:")
                and "giống nhóm URL abuse" not in sig
            ]
            has_specific_domain_alert = any(
                int(item.get("score") or 0) >= 25 and item.get("host") == top_url.domain
                for item in (domain_intelligence or [])
            )
            if not has_specific_domain_alert or explicit_signals:
                highlights.append({
                    "title": f"Đường link đáng ngờ: {top_url.url}",
                    "detail": "; ".join(explicit_signals[:2]) if explicit_signals else f"Cấu trúc đường dẫn tương đồng {top_url.probability * 100:.0f}% với mẫu link lừa đảo.",
                    "severity": "danger" if effective_url_score >= 60 else "warning",
                })
        else:
            url_summary = f"Đã kiểm tra đường link {top_url.url}; chưa thấy dấu hiệu giả mạo trong cấu trúc địa chỉ."
            url_findings = [
                "Tên miền có cấu trúc chuẩn hoặc thuộc danh sách trang chính thống đã đối chiếu.",
                "Vẫn nên kiểm tra đúng địa chỉ trên trình duyệt trước khi đăng nhập tài khoản.",
            ]
    else:
        url_summary = "Không có đường link web trong nội dung này."
        url_findings = [
            "Không phát hiện địa chỉ URL hay tên miền nào cần kiểm tra."
        ]
    components.append(
        _component(
            "url",
            "Đường link trong nội dung",
            effective_url_score,
            url_summary,
            url_findings,
        )
    )

    if domain_intelligence:
        top_domain = max(domain_intelligence, key=lambda item: int(item.get("score") or 0))
        domain_findings = list(top_domain.get("signals") or [])
        if top_domain.get("trusted") and not domain_findings:
            domain_findings.append("Tên miền khớp danh sách chính thức đã xác nhận.")
        if not domain_findings:
            domain_findings = ["Không phát hiện dấu hiệu viết nhái thương hiệu hay đuôi tên miền rủi ro cao."]
        domain_score_val = int(top_domain.get("score") or 0)
        if domain_score_val >= 25:
            highlights.append({
                "title": f"Bất thường tên miền: {top_domain.get('host') or ''}",
                "detail": "; ".join(domain_findings[:2]),
                "severity": "danger" if domain_score_val >= 50 else "warning",
            })
        components.append(
            _component(
                "domain_structure",
                "Cấu trúc tên miền",
                domain_score_val,
                f"Kiểm tra tên miền {top_domain.get('host') or ''} đối chiếu với các thương hiệu & cổng chính thức.",
                domain_findings,
            )
        )

    if qr_details:
        payment_qrs = [item for item in qr_details if item.get("kind") == "payment_qr"]
        qr_score = 30 if payment_qrs and combined_score >= 25 else (15 if payment_qrs else 0)
        qr_findings = [f"{item['label_vi']}: {item['summary']} {item['warning']}" for item in qr_details[:4]]
        components.append(
            _component(
                "qr_payload",
                "Giải mã nội dung mã QR",
                qr_score,
                f"Phát hiện {len(qr_details)} mã QR (hệ thống giải mã an toàn, không tự mở link hay chuyển tiền).",
                qr_findings,
            )
        )
        for item in qr_details[:2]:
            highlights.append({
                "title": item["label_vi"],
                "detail": f"{item['summary']} {item['warning']}",
                "severity": "danger" if combined_score >= 60 else "warning",
            })

    if include_visual:
        visual_flags = list(visual_result.flags[:6]) if visual_result.flags else []
        if visual_flags:
            visual_summary = "Đã kiểm tra metadata và dấu hiệu chỉnh sửa trên ảnh."
        else:
            visual_summary = "Không phát hiện dấu hiệu hình ảnh đáng chú ý."
            visual_flags = ["EXIF/ELA/deepfake heuristic không tạo cảnh báo."]
        components.append(
            _component(
                "visual",
                "Dấu hiệu chỉnh sửa ảnh",
                int(visual_result.visual_score),
                visual_summary,
                visual_flags,
            )
        )

    if include_visual and image_model_result.available:
        resnet_suppressed = (
            combined_level == "an_toan"
            and vlm_result is not None
            and getattr(vlm_result, "verdict", "") == "safe"
            and image_model_score >= 50
        )
        effective_img_score = 0 if resnet_suppressed else image_model_score
        if resnet_suppressed:
            image_summary = "Đã loại trừ nhiễu bố cục giao diện web đối với ảnh chụp đoạn chat / ảnh đời thường."
            image_findings = [
                "Mô hình ResNet18 chỉ chuyên nhận diện giao diện trang web đăng nhập tiếng Anh nên không dùng để kết luận trên ảnh tin nhắn hoặc ảnh chụp cá nhân."
            ]
        else:
            image_summary = "So sánh bố cục hình ảnh với các giao diện trang giả mạo đã biết (ResNet18)."
            image_findings = [image_model_result.explanation]
        components.append(
            _component(
                "image_model",
                "So sánh bố cục giao diện web",
                effective_img_score,
                image_summary,
                image_findings,
            )
        )

    if include_visual and vlm_result and getattr(vlm_result, "available", False):
        verdict_labels = {
            "safe": "rủi ro thấp",
            "suspicious": "cần kiểm tra thêm",
            "high_risk": "nguy hiểm",
            "insufficient_evidence": "chưa đủ bằng chứng",
        }
        vlm_items = list(getattr(vlm_result, "explanation_items", None) or [])
        if vlm_items:
            vlm_findings = [
                f"{item['observation']}"
                + (f" ({item['location']})" if item.get("location") else "")
                + f": {item['why_risky']}"
                for item in vlm_items[:4]
            ]
            # Use VLM's concrete per-region evidence directly as top highlights without repeating summary.
            vlm_highlights = [
                {
                    "title": f"{item['observation']}" + (f" ({item['location']})" if item.get("location") else ""),
                    "detail": item["why_risky"],
                    "severity": "danger" if int(vlm_result.risk_score) >= 60 else ("warning" if int(vlm_result.risk_score) >= 25 else "info"),
                }
                for item in vlm_items[:3]
            ]
            highlights = [*vlm_highlights, *highlights[:3]]
        else:
            vlm_findings = list(vlm_result.risk_indicators[:5])
            if not vlm_findings and vlm_result.reasoning:
                vlm_findings = [vlm_result.reasoning]
            if not vlm_findings:
                vlm_findings = ["Không phát hiện mâu thuẫn logic hay dấu hiệu giả mạo hình ảnh rõ rệt."]
        components.append(
            _component(
                "vlm_context",
                "Phân tích ngữ cảnh hình ảnh",
                int(vlm_result.risk_score),
                vlm_result.reasoning or f"Đánh giá ngữ cảnh ảnh: {verdict_labels.get(vlm_result.verdict, vlm_result.verdict)}.",
                vlm_findings,
            )
        )

    strongest = max(components, key=lambda item: item["score"])
    level_label = LEVEL_LABELS.get(combined_level, combined_level)
    if combined_level == "nguy_hiem":
        headline = "Nguy cơ lừa đảo cao — không chuyển tiền, không bấm link và không cung cấp OTP/mật khẩu."
    elif combined_level == "nghi_ngo":
        headline = "Có chi tiết bất thường — tự xác minh qua kênh chính thức trước khi thao tác."
    else:
        headline = "Chưa thấy dấu hiệu lừa đảo; vẫn kiểm tra kỹ người nhận nếu có chuyển khoản."

    technical_reason = (
        f"Nguồn đóng góp lớn nhất là {strongest['title']} "
        f"({strongest['score']}/100 – {strongest['status_label'].lower()})."
    )
    impersonated_dom = next(
        (item for item in (domain_intelligence or []) if item.get("impersonated_brand")),
        None,
    )
    if safe_browsing_result and safe_browsing_result.matches:
        matched_u = next((m.url for m in safe_browsing_result.matches if m.url), "")
        user_reason = (
            f"Đường link “{matched_u}” nằm trong danh sách trang độc hại/giả mạo của Google Safe Browsing."
            if matched_u
            else "Đường link nằm trong danh sách trang độc hại/giả mạo của Google Safe Browsing."
        )
    elif impersonated_dom and combined_score >= 25:
        user_reason = (
            f"Tên miền “{impersonated_dom.get('host')}” đang mạo danh “{impersonated_dom.get('impersonated_brand')}” "
            f"(trang chính thức: {impersonated_dom.get('official_domain')})."
        )
    elif include_visual and vlm_result and getattr(vlm_result, "available", False) and getattr(vlm_result, "reasoning", "") and combined_score >= 25:
        user_reason = vlm_result.reasoning
    elif effective_url_score >= 50 and phishvn_result.predictions:
        top_u = phishvn_result.predictions[0]
        user_reason = f"Đường link “{top_u.url}” có cấu trúc giả mạo/rủi ro cao ({top_u.probability * 100:.0f}% khớp mẫu lừa đảo)."
    elif int(text_result.risk_score) >= 25 and text_result.highlighted_terms:
        readable_type = scam_type_labels.get(text_result.scam_type, "nội dung đáng ngờ")
        quoted = ", ".join(f"“{t}”" for t in text_result.highlighted_terms[:4])
        user_reason = f"Nội dung mang dấu hiệu {readable_type}, thể hiện qua: {quoted}."
    elif highlights and combined_score >= 25:
        lead = highlights[0]
        user_reason = f"{lead['title']}: {lead['detail']}"
    elif combined_score < 25:
        if include_visual and vlm_result and getattr(vlm_result, "available", False) and getattr(vlm_result, "reasoning", ""):
            user_reason = vlm_result.reasoning
        elif phishvn_result.predictions:
            user_reason = f"Đã kiểm tra đường link “{phishvn_result.predictions[0].url}” và câu chữ; không phát hiện dấu hiệu giả mạo."
        else:
            user_reason = (
                "Đã kiểm tra câu chữ, đường dẫn"
                + (" và dấu hiệu chỉnh sửa ảnh" if include_visual else "")
                + "; không phát hiện chi tiết lừa đảo hay giả mạo."
            )
    else:
        user_reason = technical_reason

    # Remove any highlight whose detail duplicates user_reason verbatim so UI never repeats the same sentence twice.
    norm_reason = " ".join(user_reason.lower().split())
    deduped_highlights: list[dict[str, str]] = []
    for item in highlights:
        norm_detail = " ".join(str(item.get("detail", "")).lower().split())
        norm_combo = " ".join(f"{item.get('title', '')}: {item.get('detail', '')}".lower().split())
        if norm_detail == norm_reason or norm_combo == norm_reason:
            continue
        deduped_highlights.append(item)

    breakdown = {
        "verdict": {
            "level": combined_level,
            "label": level_label,
            "score": combined_score,
            "headline": headline,
            "reason": user_reason,
        },
        "highlights": deduped_highlights[:5],
        "components": components,
        "score_method": (
            "Điểm rủi ro (0–100) tổng hợp từ câu chữ, tên miền, mã QR và dấu hiệu hình ảnh để cảnh báo sớm."
        ),
        "limitations": (
            ["Ảnh mờ hoặc bị cắt góc có thể làm OCR đọc sót chữ."]
            if include_visual else []
        ) + [
            "Ảnh biên lai không chứng minh tiền đã vào tài khoản — luôn kiểm tra số dư trong app ngân hàng.",
            "Link mới tạo có thể chưa nằm trong danh sách cảnh báo của Google Safe Browsing.",
        ],
    }

    component_lines = [
        f"- {item['title']} ({item['score']}/100): {item['summary']}"
        for item in components
    ]
    plain_text = "\n".join(
        [
            f"KẾT LUẬN: {level_label} ({combined_score}/100). {headline}",
            f"LÝ DO CHÍNH: {user_reason}",
            f"CHI TIẾT ({technical_reason}):",
            *component_lines,
            "LƯU Ý: Điểm số là tín hiệu hỗ trợ ra quyết định, không phải bằng chứng chắc chắn.",
        ]
    )
    return plain_text, breakdown
