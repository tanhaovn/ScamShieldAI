"""Combine URL reputation and page content without treating page text as instructions."""
from backend.app.ai.domain_intelligence import inspect_url
from backend.app.services.analysis import analyze_content_payload
from backend.app.services.web_inspection import inspect_webpage


def analyze_url_payload(url: str) -> dict:
    page = inspect_webpage(url)
    readable_content = page["status"] != "unavailable" and page.get("access_status") not in {"challenge", "http_error", "non_html"}
    content = "\n".join(
        part
        for part in (
            url,
            *page["redirects"],
            page["final_url"],
            page["title"] if readable_content else "",
            page["description"] if readable_content else "",
            page["text"] if readable_content else "",
        )
        if part
    )
    analysis = analyze_content_payload(content)
    incomplete = page["status"] != "ok" or not page["text"].strip()

    target_url = page.get("final_url") or url
    target_domain = inspect_url(target_url)
    initial_domain = inspect_url(url)
    safe_browsing_matches = bool((analysis.get("google_safe_browsing") or {}).get("matches"))
    is_verified_official = bool(
        target_domain
        and target_domain.trusted
        and target_domain.score == 0
        and (not initial_domain or (initial_domain.trusted and initial_domain.score == 0))
        and not safe_browsing_matches
        and page["risk_score"] == 0
    )

    # Official verified websites & major platforms (Facebook, Shopee, Báo Mới, Lao Động,
    # myDTU, .gov.vn, .edu.vn, banks) naturally contain login forms, news articles about
    # police/courts, or block automated headless browsers behind login/anti-bot walls.
    # Never misclassify an official domain as a scam SMS or penalize it for anti-bot walls!
    if is_verified_official:
        score = 0
        # Normalize internal breakdown scores so the UI doesn't show false SMS keyword alarms
        for comp in analysis["analysis_breakdown"].get("components", []):
            if comp.get("key") in {"text", "url", "social_engineering", "vietnamese_text_model", "text_evasion"}:
                comp["score"] = 0
                comp["status"] = "safe"
                comp["status_label"] = "Rủi ro thấp"
                if comp.get("key") == "text":
                    comp["summary"] = (
                        f"Nội dung thuộc nền tảng chính thức ({target_domain.registered_domain}); "
                        "không chấm nhầm các bản tin báo chí hoặc nút đăng nhập chuẩn thành tin nhắn lừa đảo."
                    )
                    comp["findings"] = [
                        "Các từ ngữ trên báo điện tử, sàn thương mại điện tử hoặc cổng đăng nhập chính chủ là nội dung bình thường của nền tảng."
                    ]
        analysis["analysis_breakdown"]["highlights"] = []
        analysis["text_risk_score"] = 0
        analysis["phishvn_url_risk_score"] = 0
        analysis["phishvn_calibrated_score"] = 0
    else:
        # For non-trusted general news/article pages (>1500 chars, clean domain, no password/OTP form),
        # prevent isolated journalistic words from triggering high SMS phishing scores.
        is_clean_article_page = (
            not incomplete
            and target_domain is not None
            and target_domain.score == 0
            and not target_domain.impersonated_brand
            and page["risk_score"] == 0
            and not page.get("password_fields")
            and not page.get("sensitive_fields")
            and len(page.get("text") or "") >= 1500
            and int(analysis.get("phishvn_calibrated_score") or 0) < 25
            and not safe_browsing_matches
        )
        if is_clean_article_page and int(analysis.get("risk_score") or 0) < 75:
            score = min(int(analysis.get("risk_score") or 0), 20)
        else:
            # Inability to read a page is an assessment limitation, not evidence
            # of fraud. Keep observed scores; do not invent a 25-point floor.
            score = max(int(analysis.get("risk_score") or 0), int(page["risk_score"] or 0))

    impersonated_brand = (
        (target_domain.impersonated_brand if target_domain else "")
        or (initial_domain.impersonated_brand if initial_domain else "")
    )
    official_domain = (
        (target_domain.official_domain if target_domain and target_domain.impersonated_brand else "")
        or (initial_domain.official_domain if initial_domain else "")
    )
    if impersonated_brand:
        has_credential_trap = bool(page.get("password_fields") or page.get("sensitive_fields"))
        score = max(score, 85 if has_credential_trap else 70)

    #Untrusted page with password field + scam lure text is high-risk phishing.
    if (
        not (target_domain and target_domain.trusted)
        and (page.get("password_fields") or page.get("sensitive_fields"))
        and int(analysis.get("risk_score") or 0) >= 35
    ):
        score = max(score, 72)

    score = max(0, min(score, 100))
    insufficient = incomplete and score < 25
    level = "nguy_hiem" if score >= 60 else "nghi_ngo" if score >= 25 else "an_toan"
    if insufficient:
        level = "nghi_ngo"  # Preserve the existing DB enum; status carries abstention.
    assessment = {
        "status": "insufficient_evidence" if insufficient else "partial" if incomplete else "complete",
        "observed_risk_score": score,
        "score_explanation": (
            "Điểm chỉ phản ánh dấu hiệu đã quan sát được; lỗi tải trang, thiếu giao diện hoặc CAPTCHA không tự cộng điểm. "
            "Chưa đủ dữ liệu để chấm mức rủi ro tổng thể của nội dung chưa đọc được."
            if incomplete else
            "Điểm tổng hợp từ các dấu hiệu URL và nội dung đã đọc được; không phải xác suất lừa đảo."
        ),
    }
    page["assessment"] = assessment
    analysis.update(risk_score=score, risk_level=level, webpage=page)

    breakdown = analysis["analysis_breakdown"]
    findings = list(page["findings"])
    if incomplete and is_verified_official:
        findings.append(
            f"Trang thuộc nền tảng chính thức ({target_domain.registered_domain}) nhưng yêu cầu đăng nhập hoặc hạn chế trình duyệt xem trước tự động."
        )
    elif incomplete:
        findings.append("Chưa đọc đủ nội dung; kết quả cần xác minh thêm. Việc thiếu dữ liệu không tự cộng điểm rủi ro.")
    elif not findings:
        findings.append("Không phát hiện biểu mẫu thu thập mật khẩu/OTP bất thường trên giao diện hiển thị.")

    webpage_component_score = (
        0 if is_verified_official else int(page["risk_score"] or 0)
    )
    breakdown["components"].append({
        "key": "webpage",
        "title": "Nội dung bên trong website",
        "score": webpage_component_score,
        "status": "danger" if webpage_component_score >= 60 else "warning" if webpage_component_score >= 25 else "info" if incomplete else "safe",
        "status_label": (
            "Tên miền chính thức"
            if is_verified_official
            else ("Chưa đọc đủ" if incomplete else ("Nguy hiểm" if webpage_component_score >= 60 else "Cần chú ý" if webpage_component_score >= 25 else "Đã kiểm tra"))
        ),
        "summary": page["note"],
        "findings": findings,
    })

    labels = {
        "an_toan": "Nguy cơ thấp",
        "nghi_ngo": "Đáng nghi — cần xác minh",
        "nguy_hiem": "Nguy cơ lừa đảo cao",
    }
    if insufficient:
        labels[level] = "Chưa đủ dữ liệu để kết luận"

    shown_host = target_domain.host if target_domain else url
    reason_parts: list[str] = []
    if safe_browsing_matches:
        reason_parts.append(f"Đường link “{shown_host}” nằm trong danh sách trang độc hại của Google Safe Browsing.")
    elif impersonated_brand:
        reason_parts.append(
            f"Tên miền “{shown_host}” đang mạo danh thương hiệu “{impersonated_brand}” "
            f"(trang chính thức là {official_domain})."
        )
    elif is_verified_official:
        if incomplete:
            reason_parts.append(
                f"Đường link thuộc đúng nền tảng chính thức ({target_domain.registered_domain}), không phải tên miền giả mạo "
                "(nền tảng hạn chế đọc tự động bài đăng bên trong, vẫn cẩn thận nếu người lạ rủ chuyển tiền riêng)."
            )
        else:
            reason_parts.append(
                f"Tên miền chính thức đã xác nhận ({target_domain.registered_domain}), không có dấu hiệu giả mạo hay chuyển hướng lạ."
            )
    elif incomplete:
        reason_parts.append(
            f"Chưa đọc được nội dung bên trong “{shown_host}” ({page['note']}); không nên tin tưởng khi chưa kiểm chứng."
        )
    elif level == "nguy_hiem":
        reason_parts.append(f"Trang “{shown_host}” kết hợp nhiều dấu hiệu giả mạo hoặc thu thập thông tin nhạy cảm.")
    elif level == "nghi_ngo":
        reason_parts.append(f"Trang “{shown_host}” có chi tiết bất thường cần đối chiếu kỹ trước khi thao tác.")
    else:
        reason_parts.append(f"Đã kiểm tra tên miền “{shown_host}” và nội dung hiển thị; chưa phát hiện dấu hiệu giả mạo.")

    if page.get("title") and not incomplete and len(page["title"]) <= 90:
        reason_parts.append(f"Tiêu đề: “{page['title']}”.")
    if page["findings"] and level != "an_toan":
        reason_parts.append(page["findings"][0])

    reason = " ".join(part.strip() for part in reason_parts if part and part.strip())

    if level == "nguy_hiem":
        if impersonated_brand and official_domain:
            headline = (
                f"Đóng trang ngay — không nhập mật khẩu/OTP hay tải tệp. "
                f"Nếu cần giao dịch, tự gõ địa chỉ chính thức {official_domain}."
            )
        else:
            headline = (
                "Không đăng nhập, không nhập mã OTP/số thẻ/CCCD và không chuyển khoản theo trang này."
            )
    elif level == "nghi_ngo":
        headline = (
            "Chưa nhập mật khẩu, mã OTP hoặc thông tin cá nhân khi chưa kiểm chứng đúng tên miền chính thức."
        )
    else:
        headline = (
            "Chưa thấy dấu hiệu giả mạo; vẫn kiểm tra thanh địa chỉ trước khi đăng nhập hoặc chuyển tiền."
        )

    if insufficient:
        headline = "Chưa đánh giá được đầy đủ nội dung đích. Xác minh địa chỉ qua kênh đã biết trước khi đăng nhập, tải tệp hoặc chuyển tiền."

    breakdown["verdict"].update(
        level=level,
        label=labels[level],
        score=score,
        reason=reason,
        headline=headline,
        assessment_status=assessment["status"],
    )
    breakdown["limitations"].append(
        "Đã kiểm tra bằng trình duyệt cách ly; các nội dung ẩn sau bước đăng nhập, CAPTCHA hoặc tương tác phức tạp có thể chưa hiển thị hết."
    )
    analysis["explanation"] = "\n".join([
        f"KẾT LUẬN: {labels[level]}" + (". " if insufficient else f" ({score}/100). ") + reason,
        assessment["score_explanation"],
        f"KHUYẾN NGHỊ: {headline}",
        *(
            f"- {item['title']} ({item['score']}/100): {item['summary']} " + " ".join(item["findings"])
            for item in breakdown["components"]
        ),
        "LƯU Ý: Không có cảnh báo không đồng nghĩa website an toàn tuyệt đối.",
    ])
    analysis["suggested_action"] = headline
    return analysis
