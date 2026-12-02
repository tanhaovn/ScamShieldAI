"""Bounded, local transcription of uploaded audio/video; raw files are not retained."""
import io
import os
import re
from pathlib import Path
from threading import BoundedSemaphore, Lock

import numpy as np

from backend.app.core.config import PROJECT_ROOT
from backend.app.services.analysis import analyze_content_payload
from backend.app.services.conversation_risk import inspect_conversation
from backend.app.services.video_analysis import VIDEO_FORMATS, inspect_video

MAX_MEDIA_BYTES = 30 * 1024 * 1024
MAX_SECONDS = 180
FORMATS = {'.mp3': 'mp3', '.wav': 'wav', '.m4a': 'mov', '.mp4': 'mov', '.mov': 'mov',
           '.webm': 'matroska', '.ogg': 'ogg', '.flac': 'flac', '.mkv': 'matroska'}
_slot = BoundedSemaphore(1)
_model_lock = Lock()
_model = None


class MediaError(ValueError):
    pass


def decode_media(data: bytes, suffix: str):
    try:
        import av
    except ImportError as error:
        raise RuntimeError('Chưa cài bộ giải mã âm thanh. Chạy pip install -r requirements.txt.') from error
    if suffix not in FORMATS:
        raise MediaError('Định dạng không hỗ trợ. Chọn MP3, WAV, M4A, MP4, MOV, WEBM, OGG, FLAC hoặc MKV.')
    try:
        # Force the expected container and use in-memory IO. No network/file
        # protocols may be opened by embedded playlist/reference payloads.
        with av.open(io.BytesIO(data), format=FORMATS[suffix], options={'protocol_whitelist': ''}) as container:
            if not container.streams.audio:
                raise MediaError('File không có luồng âm thanh để phân tích.')
            if container.duration and container.duration / av.time_base > MAX_SECONDS + 1:
                raise MediaError('Chỉ hỗ trợ đoạn âm thanh/video dài tối đa 3 phút.')
            resampler = av.AudioResampler(format='s16', layout='mono', rate=16000)
            parts, count = [], 0
            for frame in container.decode(audio=0):
                for output in resampler.resample(frame):
                    array = output.to_ndarray().reshape(-1)
                    count += len(array)
                    if count > MAX_SECONDS * 16000:
                        raise MediaError('Chỉ hỗ trợ đoạn âm thanh/video dài tối đa 3 phút.')
                    parts.append(array)
            for output in resampler.resample(None):
                parts.append(output.to_ndarray().reshape(-1))
            if not parts:
                raise MediaError('Không đọc được âm thanh từ file.')
            samples = np.concatenate(parts).astype(np.float32) / 32768.0
            if len(samples) > MAX_SECONDS * 16000:
                raise MediaError('Chỉ hỗ trợ đoạn âm thanh/video dài tối đa 3 phút.')
            if len(samples) < 8000 or float(np.sqrt(np.mean(samples ** 2))) < 0.0001:
                raise MediaError('Âm thanh quá ngắn hoặc gần như im lặng; chưa đủ dữ liệu phân tích.')
            return samples
    except MediaError:
        raise
    except Exception as error:
        raise MediaError('File bị lỗi hoặc không đúng định dạng âm thanh/video đã chọn.') from error


def load_speech_model():
    global _model
    with _model_lock:
        if _model is None:
            try:
                from faster_whisper import WhisperModel
                _model = WhisperModel(os.getenv('SPEECH_MODEL', 'small'), device='cpu', compute_type='int8',
                                      cpu_threads=4, download_root=str(PROJECT_ROOT / 'models' / 'speech'))
            except Exception as error:
                raise RuntimeError('Chưa nạp được mô hình chép lời. Kiểm tra faster-whisper và tải model bằng scripts/cache_speech_model.py.') from error
    return _model


def transcribe_media(samples, progress=None):
    samples = np.asarray(samples, dtype=np.float32)
    if len(samples) and (peak := float(np.max(np.abs(samples)))) > 0:
        # Normalize quiet recordings without clipping or inventing missing words.
        samples = samples * min(5.0, 0.9 / peak)
    if os.getenv('SPEECH_BACKEND', 'whisper') == 'qwen3-onnx':
        from backend.app.services.qwen_speech import transcribe
        try:
            return transcribe(samples, progress=progress) if progress else transcribe(samples)
        except ValueError as error:
            raise MediaError(str(error)) from error
    if os.name == 'nt':
        from backend.app.services.speech_worker import transcribe_whisper_isolated
        try:
            return transcribe_whisper_isolated(samples, progress=progress)
        except ValueError as error:
            raise MediaError(str(error)) from error
    return _transcribe_whisper_inline(samples, progress=progress)


def _transcribe_whisper_inline(samples, progress=None):
    whisper_options = {'vad_filter': True}
    if os.name == 'nt':
        from backend.app.services.speech_vad import detect_speech_regions
        regions = detect_speech_regions(samples)
        if not regions:
            raise MediaError('Không phát hiện được lời nói rõ ràng. Chưa thể đánh giá nội dung âm thanh.')
        whisper_options = {'vad_filter': False, 'clip_timestamps': [
            position / 16000 for region in regions for position in (region['start'], region['end'])
        ]}
    segments, info = load_speech_model().transcribe(samples, language='vi', beam_size=3,
                                                   condition_on_previous_text=False, **whisper_options)
    rows = []
    for segment in segments:
        if progress:
            progress('Đang nhận dạng lời nói…', min(1, segment.end / max(len(samples) / 16000, .01)))
        if segment.text.strip() and segment.no_speech_prob < 0.8:
            seg_text = segment.text.strip()
            rows.append({
                'start': round(max(0, segment.start), 2),
                'end': round(min(len(samples) / 16000, segment.end), 2),
                'text': seg_text,
                'uncertain': segment.avg_logprob < -1.0,
                'needs_verification': bool(
                    re.search(r'\d|\b(?:otp|cvv|triệu|nghìn|ngàn|tỷ|tài khoản|mật khẩu|mã xác thực|mã truy cập)\b', seg_text, re.I)
                ),
            })
    if not rows:
        raise MediaError('Không nhận dạng được lời nói rõ ràng. Thử đoạn ghi âm ít nhiễu hơn.')
    return rows


def analyze_media(data: bytes, filename: str, *, progress=None, wait_for_slot=False):
    acquired = _slot.acquire(timeout=900) if wait_for_slot else _slot.acquire(blocking=False)
    if not acquired:
        raise RuntimeError('Máy chủ đang chép lời một file khác. Vui lòng thử lại sau.')
    try:
        if progress:
            progress('Đang tách âm thanh từ file…', 5)
        suffix = Path(filename).suffix.lower()
        is_video = suffix in VIDEO_FORMATS
        video = None
        speech_error = None
        segments = []
        samples = None
        try:
            samples = decode_media(data, suffix)
            if progress:
                progress('Đang chuẩn bị mô hình nhận dạng…', 10)
                segments = transcribe_media(samples, progress=lambda stage, fraction: progress(stage, 15 + 50 * fraction))
            else:
                segments = transcribe_media(samples)
        except (MediaError, RuntimeError) as error:
            if not is_video:
                raise
            speech_error = str(error)
        if is_video:
            try:
                video = inspect_video(data, suffix, progress=(lambda stage: progress(stage, 70)) if progress else None)
            except Exception as error:
                if not segments:
                    raise MediaError('Không đọc được âm thanh hoặc hình ảnh trong video. Kiểm tra định dạng, độ dài và độ phân giải.') from error
                video = {'status': 'unavailable', 'score': 0, 'frames': [], 'sample_count': 0, 'evidence': [],
                         'warnings': ['Không xử lý được hình ảnh video; kết quả chỉ dựa trên lời nói.'], 'limitations': []}
            if not segments and not video['sample_count']:
                raise MediaError('Video chưa có đủ dữ liệu đọc được để phân tích.')
        transcript = '\n'.join(row['text'] for row in segments)
        if progress:
            progress('Đang phân tích nội dung và giải thích dấu hiệu…', 85)
        analysis = analyze_content_payload(transcript)
        frame_segments = []
        for frame in (video or {}).get('frames', []):
            non_payment_qrs = [
                item['raw'] for item in frame.get('qr_details', []) if item.get('kind') != 'payment_qr'
            ] if 'qr_details' in frame else [q for q in frame.get('qr_codes', []) if not str(q).startswith('000201')]
            frame_segments.append({
                'text': '\n'.join([frame['text'], *non_payment_qrs]).strip(),
                'start': frame['timestamp'],
                'end': frame['timestamp'],
                'source': 'video_frame',
            })
        conversation = inspect_conversation([*segments, *frame_segments])
        # Keep source/frame positions and merge repeated frame-level evidence cleanly.
        deduped_conv_evidence = []
        last_frame_sig: dict[tuple[str, str], dict] = {}
        for item in conversation['evidence']:
            if item['source'] == 'video_frame':
                item['frame_index'] = item['segment_index'] - len(segments)
                norm_q = ' '.join((item.get('quote') or '').lower().split())[:200]
                sig = (str(item.get('key') or ''), norm_q)
                prev = last_frame_sig.get(sig)
                if prev is not None and float(item.get('start') or 0) - float(prev.get('end') or 0) <= 20.0:
                    prev['end'] = max(float(prev['end']), float(item['end']))
                    continue
                last_frame_sig[sig] = item
            deduped_conv_evidence.append(item)
        conversation['evidence'] = deduped_conv_evidence

        existing = {(item['source'], item['start'], item['key']) for item in conversation['evidence']}
        conversation['evidence'].extend(
            item for item in (video or {}).get('evidence', [])
            if (item['source'], item['start'], item['key']) not in existing
        )
        conversation['evidence'].sort(key=lambda item: (item['start'], -item.get('weight', 0)))

        needs_review = bool(speech_error) or any(segment.get('uncertain') for segment in segments)
        visual_incomplete = is_video and (video or {}).get('status') != 'sampled'
        score = max(
            analysis['risk_score'],
            conversation['score'],
            (video or {}).get('score', 0),
        )
        insufficient = (needs_review or visual_incomplete) and score < 25
        level = 'nguy_hiem' if score >= 60 else 'nghi_ngo' if score >= 25 else 'an_toan'
        if insufficient:
            level = 'nghi_ngo'
        hold = score >= 25 or insufficient
        conversation['decision'] = 'hold_for_verification' if hold else 'review'

        evidence_keys = {item.get('key') for item in conversation['evidence']}
        has_evasive_call = 'evasive_call' in evidence_keys and score >= 60

        if level == 'nguy_hiem':
            if has_evasive_call:
                action = (
                    'CẢNH GIÁC CUỘC GỌI GIẢ DANH / DEEPFAKE: Ngắt máy ngay, TUYỆT ĐỐI KHÔNG chuyển tiền lúc này. '
                    'Hãy tự bấm gọi lại bằng cuộc gọi di động thông thường vào số điện thoại quen thuộc đã lưu sẵn của người đó để kiểm chứng.'
                )
            elif 'app_sideload' in evidence_keys or 'remote_access' in evidence_keys:
                action = (
                    'TUYỆT ĐỐI KHÔNG tải file .apk, không bấm đường link lạ và không bật chia sẻ màn hình. '
                    'Ngắt cuộc gọi ngay để tránh bị chiếm quyền điều khiển điện thoại và ứng dụng ngân hàng.'
                )
            elif 'credentials' in evidence_keys:
                action = (
                    'DỪNG NGAY: Không đọc hoặc nhắn mã OTP, mật khẩu, mã thẻ cho người gọi dưới bất kỳ lý do nào. '
                    'Tự liên hệ tổng đài chính thức in trên thẻ/website nếu cần kiểm tra tài khoản.'
                )
            else:
                action = (
                    'TẠM DỪNG MỌI GIAO DỊCH: Không chuyển tiền theo yêu cầu trong cuộc gọi/video. '
                    'Gọi xác minh độc lập qua số điện thoại chính thức hoặc đầu mối đã biết từ trước.'
                )
        elif hold:
            action = (
                'Tạm dừng giao dịch hoặc cung cấp thông tin. Hãy nghe lại đoạn ghi âm ở các mốc đánh dấu và gọi xác minh qua kênh chính thức độc lập.'
            )
        else:
            action = (
                'Chưa phát hiện kịch bản thúc ép hay lừa đảo rõ ràng trong phần đọc được. '
                'Tuy nhiên nếu cuộc gọi có liên quan tới tiền bạc, vẫn nên xác minh người gọi qua số điện thoại quen thuộc.'
            )
        if insufficient:
            action = 'Chưa đủ dữ liệu để đánh giá toàn bộ nội dung. Kiểm tra lại nguồn video/ghi âm và xác minh độc lập trước khi chuyển tiền hoặc cung cấp thông tin.'

        severity = 'critical' if score >= 80 else 'high' if score >= 60 else 'medium' if score >= 25 else 'low'
        conversation.update(score=score, severity=severity)
        scenario_labels = {
            'payment_redirection': 'Cảnh báo giả danh yêu cầu đổi tài khoản / chuyển tiền gấp',
            'credential_theft': 'Cảnh báo dụ lấy mã OTP, mật khẩu hoặc cài ứng dụng chiếm quyền',
            'impersonation': (
                'Cảnh báo giả danh người quen / cơ quan chức năng (có dấu hiệu né tránh xác minh kiểu Deepfake)'
                if has_evasive_call
                else 'Cảnh báo mạo danh tổ chức / người có thẩm quyền để gây áp lực'
            ),
            'social_engineering': 'Phát hiện dấu hiệu thao túng tâm lý cần xác minh kỹ',
            'none': 'Chưa phát hiện kịch bản thao túng mạnh trong phần lời thoại',
        }
        summary = scenario_labels.get(conversation['scenario'], scenario_labels['none'])
        if conversation['scenario'] == 'none' and (video or {}).get('score', 0) >= 25:
            summary = 'Phát hiện chữ, mã QR hoặc đường link đáng ngờ hiển thị trên khung hình video'
        if needs_review and not conversation['evidence'] and (video or {}).get('score', 0) < 25:
            summary = 'Âm thanh chưa đủ rõ để kết luận an toàn — cần nghe kiểm tra lại'

        for index, segment in enumerate(segments):
            segment['risk_tags'] = list(dict.fromkeys(
                item['title'] for item in conversation['evidence']
                if item.get('source') == 'speech' and item.get('segment_index') == index
            ))

        media = {
            'segments': segments,
            'duration': (video or {}).get('duration') or (round(len(samples) / 16000, 2) if samples is not None else None),
            'language': 'vi',
            'transcription_model': ('Qwen3-ASR-0.6B INT8' if os.getenv('SPEECH_BACKEND', 'whisper') == 'qwen3-onnx' else f"Whisper {os.getenv('SPEECH_MODEL', 'small')}"),
            'transcription_backend': os.getenv('SPEECH_BACKEND', 'whisper'),
            'transcription_status': 'needs_review' if needs_review else 'completed',
            'timestamp_precision': 'speech_segment',
            'conversation': conversation,
            'summary': summary,
            'severity': severity,
            'score_kind': 'risk_indicator_not_probability',
            'assessment_status': 'insufficient_evidence' if insufficient else 'partial' if needs_review or visual_incomplete else 'completed',
            'speech_error': speech_error,
            'video': video,
            'deepfake': {
                'status': 'not_assessed',
                'note': (
                    'Hệ thống phát hiện thủ đoạn viện cớ sóng yếu/ngắt máy nhanh thường gặp trong cuộc gọi cắt ghép Deepfake, '
                    'nhưng chưa giám định sinh trắc học giọng nói/khuôn mặt. Hãy gọi lại bằng sóng di động thường để xác nhận!'
                    if has_evasive_call
                    else 'Chưa giám định sinh trắc học giọng giả/khuôn mặt Deepfake; điểm số thấp không chứng minh người trong video là thật.'
                ),
            },
            'limitations': [
                'Nhận dạng giọng nói tự động có thể nghe nhầm khi ồn hoặc nói nhanh; luôn bấm nghe lại trực tiếp các câu có số tiền, số tài khoản hoặc mã số.',
                'Mốc thời gian được gắn theo từng câu nói / khung hình lấy mẫu để bạn tiện tra cứu lại.',
                'Không xác thực danh tính thật của người nói. File âm thanh/video gốc không bị lưu lại trên máy chủ.',
            ],
        }

        breakdown = analysis['analysis_breakdown']
        media_highlights = list(breakdown.get('highlights') or [])
        for ev in conversation['evidence'][:5]:
            if int(ev.get('weight') or 0) >= 12 or ev.get('source') == 'video_frame':
                time_label = f"{ev['start']}s" if ev['start'] == ev['end'] else f"{ev['start']}–{ev['end']}s"
                source_tag = 'Khung hình video' if ev.get('source') == 'video_frame' else 'Lời nói'
                media_highlights.append({
                    'title': f"[{source_tag} · {time_label}] {ev['title']}",
                    'detail': f"“{ev['quote'][:180]}” — {ev['reason']}",
                    'severity': 'danger' if ev.get('severity') == 'high' else 'warning',
                })
        breakdown['highlights'] = media_highlights[:6]

        if video:
            breakdown['components'].append({
                'key': 'video_frames',
                'title': 'Hình ảnh, chữ & mã QR trong video',
                'score': video['score'],
                'status': 'danger' if video['score'] >= 60 else 'warning' if video['score'] >= 25 else 'info',
                'status_label': 'Có dấu hiệu rủi ro' if video['score'] >= 25 else ('Đã kiểm tra' if video['sample_count'] else 'Chưa đọc được'),
                'summary': f"Đã quét chữ và mã QR trên {video['sample_count']} khung hình đại diện của video.",
                'findings': [*video.get('warnings', []), *[f"Mốc {item['start']}s: {item['title']} — {item['quote'][:160]}" for item in video['evidence'][:10]]],
            })
            media['limitations'].extend(video.get('limitations', []))
        if needs_review:
            breakdown['components'].append({
                'key': 'transcription_quality',
                'title': 'Chất lượng nhận dạng âm thanh',
                'score': 0,
                'status': 'info',
                'status_label': 'Cần nghe kiểm tra lại',
                'summary': 'Một số đoạn âm thanh bị nhiễu, nhỏ hoặc không có tiếng nói rõ nên không tự động kết luận an toàn.',
                'findings': ([speech_error] if speech_error else []) + [segment['text'] for segment in segments if segment.get('uncertain')],
            })
        breakdown['components'].append({
            'key': 'conversation',
            'title': 'Phân tích kịch bản cuộc gọi / hội thoại',
            'score': conversation['score'],
            'status': 'danger' if score >= 60 else 'warning' if hold else 'safe',
            'status_label': 'Nguy hiểm cao' if score >= 60 else ('Cần xác minh' if hold else 'Chưa thấy dấu hiệu mạnh'),
            'summary': summary,
            'findings': [f"{item['start']}–{item['end']}s: “{item['quote']}” — {item['reason']}" for item in conversation['evidence']],
        })

        weighted_ev = [item for item in conversation['evidence'] if int(item.get('weight') or 0) > 0]
        if weighted_ev:
            lead_ev = max(weighted_ev, key=lambda item: int(item.get('weight') or 0))
            t_str = f"{lead_ev['start']}s" if lead_ev['start'] == lead_ev['end'] else f"{lead_ev['start']}–{lead_ev['end']}s"
            q_str = " ".join(str(lead_ev.get('quote') or '').split())[:100]
            reason_text = f"{summary} — nổi bật tại mốc {t_str}: “{q_str}”."
        else:
            reason_text = f"{summary}."
        if needs_review:
            reason_text = ('Chưa có lời nói đọc được; kết quả chỉ dựa trên khung hình lấy mẫu. ' if not segments and video
                           else 'Một số câu âm thanh bị mờ nên cần bấm nghe kiểm tra lại. ') + reason_text

        breakdown['verdict'].update(
            level=level,
            score=score,
            label='Chưa đủ dữ liệu' if insufficient else 'Nguy cơ lừa đảo cao' if score >= 60 else 'Cần xác minh kỹ' if hold else 'Nguy cơ thấp',
            assessment_status=media['assessment_status'],
            reason=reason_text,
            headline=action,
        )
        breakdown['limitations'].extend(media['limitations'])
        analysis.update(
            risk_score=score,
            risk_level=level,
            media_analysis=media,
            qr_details=(video or {}).get('qr_details', analysis.get('qr_details', [])),
            suggested_action=action,
            scam_type=conversation['scenario'] if conversation['scenario'] != 'none' else analysis.get('scam_type', 'none'),
            explanation=reason_text + ('\n' + '\n'.join(breakdown['components'][-1]['findings']) if breakdown['components'][-1]['findings'] else ''),
        )
        return analysis
    finally:
        _slot.release()
