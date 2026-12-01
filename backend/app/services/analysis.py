from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from backend.app.ai.domain_intelligence import inspect_urls
from backend.app.ai.google_safe_browsing import check_urls as check_google_safe_browsing
from backend.app.ai.phishing_model import analyze_phishing_image
from backend.app.ai.phishvn_url_model import analyze_urls_in_text, extract_url_candidates
from backend.app.ai.vlm_image_analyzer import analyze_image_context
from backend.app.ai.vn_text_model import predict_vietnamese_scam_text
from backend.app.risk.text_normalizer import normalize_for_scam_detection
from backend.app.core.config import APP_VERSION, UPLOAD_DIR, USE_DEEPFAKE_MODEL
from backend.app.risk.explanation_builder import build_analysis_explanation
from backend.app.risk.risk_engine import analyze_text
from backend.app.services.runtime import GIT_COMMIT
from backend.app.services.conversation_risk import inspect_conversation
from backend.app.visual.qr_analysis import describe_qr_payloads
from backend.app.visual.visual_forensics import analyze_image_visual


def _has_explicit_phishvn_signals(phishvn_result) -> bool:
    for pred in getattr(phishvn_result, "predictions", []) or []:
        for sig in getattr(pred, "suspicious_signals", []) or []:
            if not sig.startswith("cấu trúc quan sát được:") and "giống nhóm URL abuse" not in sig:
                return True
    return False


def _concise_evidence_snippet(quote: str, matched_text: str = "", max_len: int = 120) -> str:
    """Extract only the specific sentence/window around matched_text instead of repeating a huge message."""
    compact = " ".join(str(quote or "").split()).strip()
    if len(compact) <= max_len:
        return compact
    needle = " ".join(str(matched_text or "").split()).strip()
    if needle:
        norm_compact = normalize_for_scam_detection(compact).normalized_ascii
        idx = norm_compact.find(needle.lower())
        if idx >= 0:
            ratio = idx / max(len(norm_compact), 1)
            approx_pos = int(ratio * len(compact))
            start = max(0, approx_pos - 35)
            end = min(len(compact), start + max_len)
            snippet = compact[start:end].strip()
            return ("…" if start > 0 else "") + snippet + ("…" if end < len(compact) else "")
    return compact[:max_len].rstrip() + "…"


def analyze_content_payload(
    content: str,
    *,
    image_path: str | None = None,
    qr_codes: list[str] | None = None,
) -> dict:
    """Run the shared text, URL and optional visual pipeline."""
    qr_codes = qr_codes or []
    qr_details = describe_qr_payloads(qr_codes)
    # Keep URL and plain-text QR payloads in text analysis, while excluding raw
    # EMVCo numeric TLV blobs (000201...) so bank-account regexes don't misfire.
    analyzable_qr_texts = [
        item["raw"] for item in qr_details if item.get("kind") != "payment_qr"
    ]
    analysis_text = "\n".join(part for part in [content.strip(), *analyzable_qr_texts] if part).strip()
    url_candidates = extract_url_candidates(analysis_text)
    content_context = inspect_conversation([{'text': analysis_text, 'start': 0, 'end': 0, 'source': 'text'}])
    domain_intelligence = inspect_urls(url_candidates)

    # Only the remote reputation lookup is overlapped with local inference.
    # Running several native ML runtimes (Torch/OpenMP/OpenCV) concurrently can
    # oversubscribe CPUs or stall on Windows, so the accuracy-critical local
    # models intentionally remain sequential and deterministic.
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="reputation") as executor:
        safe_browsing_future = executor.submit(
            check_google_safe_browsing,
            url_candidates,
        )
        text_result = analyze_text(analysis_text)
        text_model = predict_vietnamese_scam_text(analysis_text)
        phishvn_result = analyze_urls_in_text(analysis_text)
        if image_path:
            visual_result = analyze_image_visual(
                image_path, use_deepfake_model=USE_DEEPFAKE_MODEL
            )
            image_model_result = analyze_phishing_image(image_path)
        safe_browsing_result = safe_browsing_future.result()

    domain_score = max(
        (int(item.get("score") or 0) for item in domain_intelligence),
        default=0,
    )
    trusted_domains_only = bool(domain_intelligence) and all(
        bool(item.get("trusted")) for item in domain_intelligence
    )
    has_lexical_url_warning = _has_explicit_phishvn_signals(phishvn_result)
    raw_phishvn_score = int(phishvn_result.risk_score)
    calibrated_phishvn_score = raw_phishvn_score
    if (
        trusted_domains_only
        and domain_score == 0
        and not safe_browsing_result.matches
    ):
        # Verified official domain (.gov.vn, .edu.vn, banks, major platforms):
        # URL structure itself is safe even if surrounding page text mentions "mật khẩu".
        calibrated_phishvn_score = 0
    elif (
        domain_intelligence
        and domain_score == 0
        and not has_lexical_url_warning
        and not safe_browsing_result.matches
    ):
        # Clean standard HTTPS domain with zero structural/brand/lure risk:
        # suppress uncalibrated short-URL false positives from HistGB.
        calibrated_phishvn_score = min(raw_phishvn_score, 15)
    elif (
        raw_phishvn_score >= 60
        and domain_score < 50
        and int(text_result.risk_score) < 25
        and not safe_browsing_result.matches
    ):
        calibrated_phishvn_score = 45

    if image_path:
        image_model_score = int(image_model_result.probability * 100)
        vlm_result = analyze_image_context(
            image_path,
            ocr_text=analysis_text,
            qr_codes=qr_codes,
            visual_flags=visual_result.flags,
            image_model_probability=(
                image_model_result.probability if image_model_result.available else None
            ),
            phishvn_url_score=int(phishvn_result.risk_score),
            phishvn_predictions=(
                phishvn_result.predictions_as_dicts()
                if hasattr(phishvn_result, "predictions_as_dicts")
                else []
            ),
            gradcam_path=str(getattr(image_model_result, "gradcam_path", "") or ""),
            gradcam_focus_regions=list(
                getattr(image_model_result, "gradcam_focus_regions", None) or []
            ),
            image_model_label=str(
                getattr(image_model_result, "label", "unavailable") or "unavailable"
            ),
        )
    else:
        visual_result = SimpleNamespace(visual_score=0, flags=[])
        image_model_result = SimpleNamespace(
            available=False,
            probability=0.0,
            label="not_applicable",
            explanation="Không áp dụng model hình ảnh cho nguồn dữ liệu này.",
        )
        image_model_score = 0
        vlm_result = SimpleNamespace(
            available=False,
            risk_score=0,
            verdict="not_applicable",
            confidence=0.0,
            risk_indicators=[],
            observed_text=[],
            reasoning="",
            recommended_action="",
            model_name="Vision-Language Model",
            note="Không áp dụng phân tích ngữ cảnh ảnh cho nguồn dữ liệu này.",
        )

    vlm_confident_safe = bool(
        image_path
        and getattr(vlm_result, "available", False)
        and getattr(vlm_result, "verdict", "") == "safe"
        and float(getattr(vlm_result, "confidence", 0.0) or 0.0) >= 0.65
        and getattr(vlm_result, "explanation_source", "") == "vision_language_model"
        and int(text_result.risk_score) < 25
        and calibrated_phishvn_score < 25
        and domain_score < 20
        and not safe_browsing_result.matches
    )
    domain_gated_safe = bool(
        image_path
        and getattr(vlm_result, "available", False)
        and getattr(vlm_result, "verdict", "") == "safe"
        and int(getattr(vlm_result, "risk_score", 0) or 0) == 0
        and int(text_result.risk_score) == 0
        and content_context['score'] < 25
        and calibrated_phishvn_score < 25
        and domain_score < 20
        and not safe_browsing_result.matches
    )

    primary_scores = [int(text_result.risk_score)]
    if content_context['score'] >= 25:
        primary_scores.append(content_context['score'])
    # A small local baseline is supporting evidence. It cannot declare safety
    # or escalate arbitrary benign text without a corroborating content signal.
    text_model_used = bool(text_model.available and text_model.probability >= .75 and text_result.risk_score >= 25)
    if text_model_used:
        primary_scores.append(text_model.risk_score)
    if (
        phishvn_result.available
        and phishvn_result.predictions
        and calibrated_phishvn_score
    ):
        primary_scores.append(calibrated_phishvn_score)
    if domain_score >= 20:
        primary_scores.append(domain_score)
    if safe_browsing_result.matches:
        primary_scores.append(int(safe_browsing_result.risk_score))
    if image_path and vlm_result.available:
        primary_scores.append(int(vlm_result.risk_score))
    has_non_resnet_evidence = bool(
        int(text_result.risk_score) >= 25
        or content_context['score'] >= 25
        or calibrated_phishvn_score >= 25
        or domain_score >= 20
        or safe_browsing_result.matches
        or int(visual_result.visual_score) >= 20
    )
    if (
        image_path
        and image_model_result.available
        and image_model_score >= 70
        and not vlm_confident_safe
        and not domain_gated_safe
    ):
        # ResNet18 is a web-login layout model; without corroborating text, URL, QR,
        # or forensic evidence it can raise 'review' (capped at 42), not 'high_risk'.
        primary_scores.append(image_model_score if has_non_resnet_evidence else min(image_model_score, 42))

    secondary_scores = []
    if image_path:
        secondary_scores.append(int(visual_result.visual_score))
        if image_model_result.available:
            secondary_scores.append(image_model_score)

    max_primary = max(primary_scores)
    avg_primary = sum(primary_scores) / max(len(primary_scores), 1)

    if image_path and vlm_result.available and vlm_confident_safe:
        combined_score = min(int(max_primary * 0.35), 15)
    elif max_primary >= 60:
        corroborating = [score for score in primary_scores if score >= 40]
        if len(corroborating) >= 2:
            combined_score = int(
                0.75 * max_primary
                + 0.25 * (sum(corroborating) / len(corroborating))
            )
        else:
            combined_score = int(0.85 * max_primary + 0.15 * avg_primary)
    elif max_primary >= 25:
        combined_score = int(0.70 * max_primary + 0.30 * avg_primary)
    else:
        combined_score = int(avg_primary)

    if secondary_scores and max(secondary_scores) >= 50 and combined_score >= 25:
        combined_score = min(100, combined_score + int(0.12 * max(secondary_scores)))

    if domain_score >= 20 and not trusted_domains_only:
        combined_score = max(combined_score, min(domain_score, 85))
    if (
        image_path
        and int(text_result.risk_score) >= 40
        and int(vlm_result.risk_score) >= 45
        and "biểu mẫu đăng nhập/xác thực" in text_result.highlighted_terms
    ):
        combined_score = max(combined_score, 60)
    if (
        trusted_domains_only
        and domain_score < 20
        and int(text_result.risk_score) < 25
        and not safe_browsing_result.matches
        # An official URL in OCR cannot establish safety of the whole image.
        and (not image_path or vlm_confident_safe)
    ):
        combined_score = min(combined_score, 15)

    has_payment_qr = any(item.get("kind") == "payment_qr" for item in qr_details)
    normalized_ascii_check = normalize_for_scam_detection(analysis_text).normalized_ascii
    has_receive_bait = any(
        bait in normalized_ascii_check
        for bait in ("nhan tien", "hoan tien", "trung thuong", "nhan qua", "nhan ho tro", "mo khoa tai khoan")
    )
    if has_payment_qr and has_receive_bait:
        combined_score = max(combined_score, 80)

    if content_context['score'] >= 25:
        combined_score = max(combined_score, content_context['score'])
    combined_score = max(0, min(combined_score, 100))
    if combined_score >= 60:
        combined_level = "nguy_hiem"
    elif combined_score >= 25:
        combined_level = "nghi_ngo"
    else:
        combined_level = "an_toan"

    combined_scam_type = text_result.scam_type
    if content_context['score'] >= 60:
        combined_scam_type = content_context['scenario']
    if has_payment_qr and has_receive_bait:
        combined_scam_type = "fake_invoice"
    if safe_browsing_result.matches:
        combined_scam_type = "verified_unsafe_url"
    elif domain_score >= 50:
        combined_scam_type = "phishing_url"
    elif (
        calibrated_phishvn_score >= 50
        and calibrated_phishvn_score >= text_result.risk_score
    ):
        combined_scam_type = "phishing_url"
    elif (
        image_path
        and image_model_result.available
        and image_model_score >= 65
        and combined_scam_type == "none"
        and not vlm_confident_safe
        and not domain_gated_safe
    ):
        combined_scam_type = "phishing"

    impersonated_domain = next(
        (item for item in domain_intelligence if item.get("impersonated_brand")),
        None,
    )
    suggested_action = text_result.suggested_action
    if image_path and getattr(vlm_result, "available", False) and getattr(vlm_result, "recommended_action", ""):
        suggested_action = vlm_result.recommended_action
    if content_context['score'] >= 25 and not (image_path and getattr(vlm_result, "recommended_action", "") and combined_score >= 60):
        suggested_action = 'Tạm dừng yêu cầu chuyển tiền hoặc chia sẻ thông tin. Gọi trực tiếp người phụ trách hoặc người quen qua số điện thoại đã lưu sẵn để xác minh.'
    if has_payment_qr and has_receive_bait:
        suggested_action = (
            "TUYỆT ĐỐI KHÔNG quét mã QR này! Đây là mã VietQR dùng để CHUYỂN TIỀN ĐI từ tài khoản của bạn, "
            "không có chức năng nhận tiền, hoàn tiền hay nhận thưởng."
        )
    elif safe_browsing_result.matches:
        suggested_action = (
            "Google Safe Browsing đã xác nhận đây là đường link nguy hiểm. "
            "Tuyệt đối KHÔNG mở link, không đăng nhập và không cung cấp mã OTP hoặc thông tin thẻ."
        )
    elif impersonated_domain:
        suggested_action = (
            f"Tên miền “{impersonated_domain['host']}” đang giả mạo “{impersonated_domain['impersonated_brand']}”. "
            f"KHÔNG bấm link hay nhập mật khẩu/OTP; nếu cần giao dịch hãy tự gõ địa chỉ chính thức {impersonated_domain['official_domain']}."
        )
    elif domain_score >= 50:
        suggested_action = (
            "Cấu trúc tên miền có dấu hiệu giả mạo hoặc chứa tệp nguy hiểm. Không mở link, không cài đặt file lạ; "
            "hãy tự mở ứng dụng/website chính thức để kiểm tra."
        )
    elif calibrated_phishvn_score >= 60:
        suggested_action = (
            "KHÔNG mở đường link này, KHÔNG đăng nhập hoặc cung cấp mã OTP/thông tin thanh toán. "
            "Hãy tự nhập địa chỉ website chính thức hoặc gọi tổng đài của tổ chức để xác minh."
        )
    elif calibrated_phishvn_score >= 25 and text_result.risk_score < 25:
        suggested_action = (
            "Đường link có dấu hiệu cần kiểm tra thêm (link rút gọn hoặc tên miền lạ). "
            "Không bấm trực tiếp; hãy kiểm tra rõ tên miền đích trước khi thao tác."
        )
    elif (
        image_path
        and image_model_result.available
        and image_model_score >= 65
        and not vlm_confident_safe
        and not getattr(vlm_result, "recommended_action", "")
    ):
        suggested_action = (
            "Ảnh có bố cục rất giống các trang đăng nhập giả mạo. Không nhập mật khẩu, mã OTP hoặc "
            "thông tin thanh toán; hãy tự mở ứng dụng hay website chính thức."
        )

    combined_explanation, analysis_breakdown = build_analysis_explanation(
        extracted_text=analysis_text,
        text_result=text_result,
        phishvn_result=phishvn_result,
        safe_browsing_result=safe_browsing_result,
        phishvn_display_score=calibrated_phishvn_score,
        domain_intelligence=domain_intelligence,
        visual_result=visual_result,
        image_model_result=image_model_result,
        image_model_score=image_model_score,
        vlm_result=vlm_result,
        combined_score=combined_score,
        combined_level=combined_level,
        include_visual=bool(image_path),
        qr_details=qr_details,
    )

    gradcam_path_value = str(getattr(image_model_result, "gradcam_path", "") or "")
    normalization = normalize_for_scam_detection(analysis_text)
    analysis_breakdown['verdict']['headline'] = suggested_action
    if content_context['score'] >= 25:
        concise_se_findings = []
        for item in content_context['evidence'][:8]:
            snippet = _concise_evidence_snippet(item.get('quote', ''), item.get('matched_text', ''))
            concise_se_findings.append(f"{item['title']}: “{snippet}” — {item['reason']}")
        analysis_breakdown['components'].append({
            'key': 'social_engineering', 'title': 'Yêu cầu và ngữ cảnh thao túng',
            'score': content_context['score'], 'status': 'danger' if content_context['score'] >= 60 else 'warning',
            'status_label': 'Nguy hiểm' if content_context['score'] >= 60 else 'Cần xác minh',
            'summary': f"Phát hiện {len(content_context['evidence'])} dấu hiệu thao túng/thúc ép trực tiếp trong câu chữ.",
            'findings': concise_se_findings,
        })
        context_reason = '; '.join(dict.fromkeys(item['title'] for item in content_context['evidence']))
        combined_explanation += '\nDẤU HIỆU THEO NGỮ CẢNH: ' + context_reason
        has_vlm_items = bool(image_path and getattr(vlm_result, "explanation_items", None))
        sorted_ev = sorted(content_context['evidence'], key=lambda x: -int(x.get('weight') or 0))
        if not has_vlm_items:
            existing_titles = {h.get('title') for h in analysis_breakdown.get('highlights', [])}
            seen_quotes: set[str] = set()
            for item in sorted_ev:
                if int(item.get('weight') or 0) < 12 or item['title'] in existing_titles:
                    continue
                snippet = _concise_evidence_snippet(item.get('quote', ''), item.get('matched_text', ''), 100)
                norm_snip = snippet[:60].lower()
                if norm_snip in seen_quotes:
                    continue
                seen_quotes.add(norm_snip)
                analysis_breakdown['highlights'].append({
                    'title': item['title'],
                    'detail': f"“{snippet}” — {item['reason']}",
                    'severity': 'danger' if int(item.get('weight') or 0) >= 25 else 'warning',
                })
                existing_titles.add(item['title'])
                if len(seen_quotes) >= 2:
                    break
            analysis_breakdown['highlights'] = analysis_breakdown['highlights'][:5]
        # Only replace verdict.reason on text/document inputs when no more specific domain/SafeBrowsing/VLM reason exists
        if (
            not image_path
            and not safe_browsing_result.matches
            and not impersonated_domain
            and calibrated_phishvn_score < 50
            and sorted_ev
        ):
            top_ev = sorted_ev[0]
            top_snip = _concise_evidence_snippet(top_ev.get('quote', ''), top_ev.get('matched_text', ''), 95)
            analysis_breakdown['verdict']['reason'] = f"{top_ev['title']} — chi tiết: “{top_snip}”."
    if text_model.available:
        analysis_breakdown['components'].append({
            'key': 'vietnamese_text_model', 'title': 'Model văn bản tiếng Việt',
            'score': text_model.risk_score, 'status': 'warning' if text_model_used else 'info',
            'status_label': 'Tín hiệu hỗ trợ' if text_model_used else 'Tham khảo',
            'summary': f"{text_model.model_name}: khớp {text_model.probability * 100:.0f}% với mẫu văn bản {text_model.predicted_scam_type}.",
            'findings': ['Chỉ dùng để củng cố cảnh báo khi đã có từ khóa/ngữ cảnh đáng ngờ đi kèm.'],
        })
    if normalization.evasion_signals:
        analysis_breakdown['components'].append({
            'key': 'text_evasion', 'title': 'Chữ viết và dấu hiệu né bộ lọc',
            'score': normalization.evasion_score_bonus, 'status': 'info', 'status_label': 'Cần đối chiếu',
            'summary': 'Phát hiện cách viết lách ký tự/viết tắt thường dùng để né bộ lọc từ khóa.',
            'findings': normalization.evasion_signals,
        })
    gradcam_url = ""
    if gradcam_path_value:
        gradcam_path = Path(gradcam_path_value)
        try:
            relative_gradcam_path = gradcam_path.resolve().relative_to(UPLOAD_DIR.resolve())
            if gradcam_path.is_file():
                gradcam_url = f"/uploads/{relative_gradcam_path.as_posix()}"
        except ValueError:
            gradcam_url = ""
    gradcam_target_class = str(
        getattr(image_model_result, "gradcam_target_class", "") or ""
    )
    gradcam_target_score = (
        image_model_score
        if gradcam_target_class == "phishing"
        else 100 - image_model_score
    )

    return {
        "extracted_text": content,
        "risk_score": combined_score,
        "risk_level": combined_level,
        "text_risk_score": text_result.risk_score,
        "text_model": {"available": text_model.available, "model": text_model.model_name,
                       "probability": text_model.probability if text_model.available else None,
                       "used_in_score": text_model_used, "predicted_scam_type": text_model.predicted_scam_type},
        "text_normalization": {"evasion_signals": normalization.evasion_signals,
                               "abbreviations_expanded": normalization.abbreviations_expanded},
        "phishvn_available": phishvn_result.available,
        "phishvn_model": phishvn_result.model_name,
        "phishvn_url_risk_score": calibrated_phishvn_score,
        "phishvn_raw_score": raw_phishvn_score,
        "phishvn_calibrated_score": calibrated_phishvn_score,
        "phishvn_urls": phishvn_result.predictions_as_dicts(),
        "google_safe_browsing": safe_browsing_result.to_dict(),
        "domain_intelligence": domain_intelligence,
        "visual_risk_score": visual_result.visual_score,
        "image_model_available": image_model_result.available,
        "image_model_label": image_model_result.label,
        "image_model_score": image_model_score,
        "image_model_gradcam": {
            "available": bool(
                getattr(image_model_result, "gradcam_available", False) and gradcam_url
            ),
            "image_url": gradcam_url,
            "method": "Grad-CAM",
            "target_class": gradcam_target_class,
            "target_score": gradcam_target_score if gradcam_target_class else 0,
            "target_layer": "layer4[-1]",
            "note": str(getattr(image_model_result, "gradcam_note", "") or ""),
            "focus_regions": list(
                getattr(image_model_result, "gradcam_focus_regions", None) or []
            ),
        },
        "vlm_analysis": (
            vlm_result.to_dict() if hasattr(vlm_result, "to_dict") else vars(vlm_result)
        ),
        "scam_type": combined_scam_type,
        "highlighted_terms": text_result.highlighted_terms,
        "visual_flags": visual_result.flags,
        "qr_codes": qr_codes,
        "qr_details": qr_details,
        "explanation": combined_explanation,
        "analysis_breakdown": analysis_breakdown,
        "suggested_action": suggested_action,
        "detector": {"app_version": APP_VERSION, "git_commit": GIT_COMMIT},
    }


def local_analysis_response(payload: dict, source_type: str, filename: str) -> dict:
    return {
        **payload,
        "scan_id": None,
        "image_url": "",
        "original_filename": filename,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "storage": "local_storage",
        "source_type": source_type,
        "scam_category_id": None,
    }
