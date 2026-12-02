"""Bounded video frame sampling with OCR/QR evidence. No face authenticity claims."""
import base64
import hashlib
import io
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.ocr.ocr_service import extract_text_and_boxes
from backend.app.ocr.highlight_service import build_suspicious_regions
from backend.app.visual.qr_analysis import decode_qr_codes, describe_qr_payloads
from backend.app.services.analysis import analyze_content_payload
from backend.app.services.conversation_risk import inspect_conversation

VIDEO_FORMATS = {'.mp4', '.mov', '.webm', '.mkv'}
MAX_FRAMES = 12
MAX_DECODED_FRAMES = 6000


def sample_video_frames(data, suffix):
    """Yield small RGB frames, with actual presentation timestamps, in order."""
    import av
    fmt = 'mov' if suffix in {'.mp4', '.mov'} else 'matroska'
    started = time.monotonic()
    with av.open(io.BytesIO(data), format=fmt, options={'protocol_whitelist': ''}) as container:
        if not container.streams.video:
            return
        stream = container.streams.video[0]
        stream.codec_context.thread_count = 1
        if stream.width * stream.height > 3840 * 2160:
            raise ValueError('Video tối đa độ phân giải 4K.')
        known_duration = float(container.duration / av.time_base) if container.duration else None
        duration = known_duration or 180
        if duration > 181:
            raise ValueError('Chỉ hỗ trợ video dài tối đa 3 phút.')
        interval = max(2., min(15., duration / MAX_FRAMES))
        next_sample, count = 0., 0
        for index, frame in enumerate(container.decode(video=0)):
            if index >= MAX_DECODED_FRAMES or time.monotonic() - started > 75 or count >= MAX_FRAMES:
                break
            if frame.time is None:
                continue
            timestamp = float(frame.time)
            if timestamp > 180:
                raise ValueError('Chỉ hỗ trợ video dài tối đa 3 phút.')
            if timestamp + .001 < next_sample:
                continue
            if frame.width * frame.height > 3840 * 2160:
                raise ValueError('Video tối đa độ phân giải 4K; hãy giảm độ phân giải trước khi tải lên.')
            # Reformat before conversion to PIL to bound stored images and OCR.
            scale = min(1., 960 / max(frame.width, frame.height))
            image = frame.reformat(width=max(2, int(frame.width * scale)),
                                   height=max(2, int(frame.height * scale)), format='rgb24').to_image()
            image.info['video_duration'] = known_duration
            yield round(timestamp, 2), image
            next_sample = timestamp + interval
            count += 1


def _concise_frame_reason(analysis: dict | None, qr_details: list[dict]) -> tuple[str, str]:
    """Build a short, user-friendly title and reason for a flagged video frame."""
    payment_qrs = [item for item in qr_details if item.get('kind') == 'payment_qr']
    url_qrs = [item for item in qr_details if item.get('kind') == 'url_qr']
    if payment_qrs:
        return (
            'Mã QR chuyển khoản xuất hiện trong video',
            payment_qrs[0]['summary'] + ' ' + payment_qrs[0]['warning'],
        )
    if url_qrs:
        return (
            'Mã QR dẫn tới đường link trong video',
            url_qrs[0]['summary'] + ' ' + url_qrs[0]['warning'],
        )
    if analysis:
        suspicious_urls = [
            row['url'] for row in analysis.get('phishvn_urls', [])
            if int(row.get('risk_score') or 0) >= 25
        ]
        if suspicious_urls:
            return (
                f"Đường link đáng ngờ trên màn hình: {suspicious_urls[0]}",
                'Không tự nhập hoặc bấm vào đường link hiển thị trong video khi chưa xác minh tên miền chính thức.',
            )
        terms = analysis.get('highlighted_terms') or []
        if terms:
            return (
                'Chữ cảnh báo / yêu cầu nhạy cảm trên khung hình',
                f"Trên khung hình xuất hiện cụm từ đáng chú ý: {', '.join(terms[:5])}.",
            )
    return (
        'Nội dung đáng chú ý trên khung hình video',
        'Khung hình chứa văn bản hoặc đường dẫn có dấu hiệu rủi ro cần kiểm tra kỹ.',
    )


def _dedupe_frame_evidence(items: list[dict]) -> list[dict]:
    """Merge consecutive video-frame evidence items that repeat the exact same text/signal."""
    merged: list[dict] = []
    last_by_sig: dict[tuple[str, str], dict] = {}
    for item in items:
        norm_quote = ' '.join((item.get('quote') or '').lower().split())[:240]
        sig = (str(item.get('key') or ''), norm_quote)
        prev = last_by_sig.get(sig)
        if prev is not None and float(item.get('start') or 0) - float(prev.get('end') or 0) <= 20.0:
            prev['end'] = max(float(prev.get('end') or 0), float(item.get('end') or item.get('start') or 0))
            prev['weight'] = max(int(prev.get('weight') or 0), int(item.get('weight') or 0))
            continue
        copy_item = dict(item)
        merged.append(copy_item)
        last_by_sig[sig] = copy_item
    return merged


def inspect_video(data, suffix, progress=None):
    frames, raw_evidence, warnings = [], [], []
    score, duration = 0, None
    all_qr_details: list[dict] = []
    seen_qr_raws: set[str] = set()
    # Per-scan caches only: repeated slides need no duplicate OCR/inference.
    # Exact pixels (including size/mode), never perceptual similarity, key OCR
    # reuse so a small change to an OTP, account number or QR is still read.
    frame_reads = {}
    content_analyses = {}
    with TemporaryDirectory(prefix='scam-video-') as tmp:
        for index, (timestamp, image) in enumerate(sample_video_frames(data, suffix)):
            duration = image.info.get('video_duration') or duration
            if progress:
                progress(f'Đang đọc chữ và mã QR trên khung hình {index + 1}…')
            path = Path(tmp) / f'frame-{index}.jpg'
            frame_key = (image.mode, image.size, hashlib.sha256(image.tobytes()).digest())
            if frame_key not in frame_reads:
                image.save(path, quality=90)
                text, boxes = extract_text_and_boxes(str(path), timeout=5)
                qr_codes = decode_qr_codes(str(path))
                frame_reads[frame_key] = (text, boxes, qr_codes)
            else:
                text, boxes, qr_codes = frame_reads[frame_key]
            qr_details = describe_qr_payloads(qr_codes)
            for qr_item in qr_details:
                if qr_item['raw'] not in seen_qr_raws:
                    seen_qr_raws.add(qr_item['raw'])
                    all_qr_details.append(qr_item)
            has_content = bool(text.strip() or qr_codes)
            analysis = None
            if has_content:
                content_key = (text, tuple(qr_codes))
                if content_key not in content_analyses:
                    content_analyses[content_key] = analyze_content_payload(text, qr_codes=qr_codes)
                analysis = content_analyses[content_key]
            non_payment_qrs = [item['raw'] for item in qr_details if item.get('kind') != 'payment_qr']
            display_content = '\n'.join(part for part in [text.strip(), *(item['summary'] for item in qr_details if item.get('kind') == 'payment_qr'), *non_payment_qrs] if part).strip()
            context = inspect_conversation([{'text': '\n'.join([text, *non_payment_qrs]).strip(), 'start': timestamp, 'end': timestamp, 'source': 'video_frame'}])
            has_payment_qr = any(item.get('kind') == 'payment_qr' for item in qr_details)
            frame_score = max(
                analysis['risk_score'] if analysis else 0,
                context['score'],
                30 if has_payment_qr else 0,
            )
            score = max(score, frame_score)
            terms = (analysis['highlighted_terms'] if analysis else []) + [item['matched_text'] for item in context['evidence']]
            urls = [row['url'] for row in analysis.get('phishvn_urls', []) if int(row.get('risk_score') or 0) >= 25] if analysis else []
            regions = build_suspicious_regions(boxes, terms, urls)
            thumb = image.copy()
            thumb.thumbnail((640, 640))
            buffer = io.BytesIO()
            thumb.save(buffer, format='JPEG', quality=65)
            row = {
                'timestamp': timestamp,
                'text': text[:6000],
                'qr_codes': qr_codes,
                'qr_details': qr_details,
                'risk_score': frame_score,
                'width': image.width,
                'height': image.height,
                'regions': regions,
                'thumbnail': 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii'),
            }
            frames.append(row)
            raw_evidence.extend({**item, 'frame_index': index} for item in context['evidence'])
            if frame_score >= 25 and not context['evidence']:
                frame_title, frame_reason = _concise_frame_reason(analysis, qr_details)
                raw_evidence.append({
                    'key': 'visual_content',
                    'source': 'video_frame',
                    'start': timestamp,
                    'end': timestamp,
                    'frame_index': index,
                    'title': frame_title,
                    'quote': (display_content or text or ', '.join(qr_codes))[:800],
                    'reason': frame_reason,
                    'severity': 'high' if frame_score >= 60 else 'medium',
                    'weight': frame_score,
                })
    evidence = _dedupe_frame_evidence(raw_evidence)
    if not frames:
        warnings.append('Không trích xuất được khung hình video để đọc chữ và mã QR.')
    if frames and not any(row['text'] or row['qr_codes'] for row in frames):
        warnings.append('Trên các khung hình đã kiểm tra không có chữ hoặc mã QR hiển thị; hệ thống đánh giá chủ yếu qua lời thoại.')
    return {
        'status': 'sampled' if frames else 'unavailable',
        'score': score,
        'frames': frames,
        'qr_details': all_qr_details,
        'duration': duration,
        'sample_count': len(frames),
        'evidence': evidence[:40],
        'warnings': warnings,
        'method': 'sampled_frames_ocr_qr',
        'limitations': [
            'Hệ thống lấy mẫu tối đa 12 khung hình đại diện nên chữ/mã QR lướt qua quá nhanh giữa các mốc có thể bị sót.',
            'Hệ thống kiểm tra lời nói, văn bản và mã QR trên màn hình; chưa xác thực sinh trắc học khuôn mặt/giọng nói Deepfake.',
        ],
    }
