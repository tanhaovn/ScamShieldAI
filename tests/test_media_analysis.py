import io
import wave
from copy import deepcopy

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import media_analysis as media
from backend.app.services.conversation_risk import inspect_conversation


def segments(text):
    return [{'start': 12.0, 'end': 25.0, 'text': text, 'uncertain': False}]


@pytest.mark.parametrize('text', [
    'Tôi là giám đốc. Chuyển tiền gấp ngay bây giờ, giữ bí mật.',
    'Đổi tài khoản nhận tiền, bỏ qua bước phê duyệt.',
    'Gửi mã OTP cho tôi ngay lập tức.',
])
def test_social_engineering_requests_trigger_verification_with_evidence(text):
    result = inspect_conversation(segments(text))
    assert result['score'] >= 60
    assert result['decision'] == 'hold_for_verification'
    assert result['evidence']
    assert all(item['start'] == 12 and item['end'] == 25 and item['quote'] for item in result['evidence'])


@pytest.mark.parametrize('text', [
    'Hẹn bạn sáng mai đi uống cà phê.',
    'Không bao giờ gửi mã OTP cho bất kỳ ai.',
    'Đừng bỏ qua bước phê duyệt.',
    'Tuyệt đối không cung cấp mật khẩu qua điện thoại.',
])
def test_benign_and_safety_advice_do_not_trigger_hold(text):
    result = inspect_conversation(segments(text))
    assert result['decision'] == 'review'
    assert not result['evidence']


def wav_bytes(seconds=1, silent=False):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(16000)
        samples = np.zeros(int(seconds * 16000), dtype=np.int16) if silent else (np.sin(np.arange(int(seconds * 16000)) * 440 * 2 * np.pi / 16000) * 8000).astype(np.int16)
        output.writeframes(samples.tobytes())
    return buffer.getvalue()


def test_real_decoder_reads_wav_locally():
    samples = media.decode_media(wav_bytes(), '.wav')
    assert samples.dtype == np.float32
    assert len(samples) == 16000


def test_real_decoder_extracts_audio_from_video_container():
    import av
    buffer = io.BytesIO()
    with av.open(buffer, mode='w', format='matroska') as container:
        video = container.add_stream('mpeg4', rate=1)
        video.width = video.height = 32
        video.pix_fmt = 'yuv420p'
        video.codec_context.thread_count = 1
        audio = container.add_stream('pcm_s16le', rate=16000)
        audio.layout = 'mono'
        picture = av.VideoFrame.from_ndarray(np.zeros((32, 32, 3), dtype=np.uint8), format='rgb24')
        for packet in video.encode(picture):
            container.mux(packet)
        for packet in video.encode(None):
            container.mux(packet)
        signal = (np.sin(np.arange(16000) * .1) * 5000).astype(np.int16).reshape(1, -1)
        frame = av.AudioFrame.from_ndarray(signal, format='s16', layout='mono')
        frame.sample_rate = 16000
        for packet in audio.encode(frame):
            container.mux(packet)
        for packet in audio.encode(None):
            container.mux(packet)
    samples = media.decode_media(buffer.getvalue(), '.mkv')
    assert len(samples) == 16000


@pytest.mark.parametrize('data', [b'not a real wav', wav_bytes(silent=True), wav_bytes(seconds=181)], ids=['corrupt', 'silent', 'over_duration_limit'])
def test_invalid_silent_or_too_long_audio_is_rejected(data):
    with pytest.raises(media.MediaError):
        media.decode_media(data, '.wav')


def test_analysis_separates_content_from_deepfake(monkeypatch):
    monkeypatch.setattr(media, 'transcribe_media', lambda samples: segments('Tôi là giám đốc. Chuyển tiền gấp ngay bây giờ, giữ bí mật.'))
    result = media.analyze_media(wav_bytes(), 'call.wav')
    assert result['risk_level'] == 'nguy_hiem'
    assert result['media_analysis']['deepfake']['status'] == 'not_assessed'
    assert result['media_analysis']['conversation']['decision'] == 'hold_for_verification'
    assert result['analysis_breakdown']['verdict']['score'] == result['risk_score']
    assert 'file' not in result['media_analysis']


def test_media_endpoint_validation_and_missing_model(monkeypatch):
    from backend.app.api.routers import media as route
    with TestClient(app) as client:
        assert client.post('/check-media', files={'file': ('bad.exe', b'anything')}).status_code == 422
        assert client.post('/check-media', files={'file': ('empty.wav', b'')}).status_code == 422
        monkeypatch.setattr(route, 'MAX_MEDIA_BYTES', 4)
        assert client.post('/check-media', files={'file': ('big.wav', b'12345')}).status_code == 413
        def unavailable(*args):
            raise RuntimeError('Speech model unavailable')
        monkeypatch.setattr(route, 'analyze_media', unavailable)
        response = client.post('/check-media', files={'file': ('clip.wav', b'123')})
        assert response.status_code == 503
        assert 'risk_score' not in response.json()


def test_account_history_keeps_transcript_and_evidence(monkeypatch):
    from backend.app.api.routers import media as route
    from backend.app.core.security import create_token, hash_password
    from backend.app.db.database import SessionLocal
    from backend.app.db.models import User
    import uuid
    monkeypatch.setattr(media, 'transcribe_media', lambda samples: segments('Gửi mã OTP cho tôi ngay lập tức.'))
    analysis = media.analyze_media(wav_bytes(), 'call.wav')
    monkeypatch.setattr(route, 'analyze_media', lambda *args: deepcopy(analysis))
    with TestClient(app) as client:
        guest = client.post('/check-media', files={'file': ('call.wav', wav_bytes())})
        assert guest.status_code == 200
        assert guest.json()['source_type'] == 'media'
        assert guest.json()['storage'] == 'local_storage'
        with SessionLocal() as db:
            user = User(email=f'{uuid.uuid4().hex}@example.com', password_hash=hash_password('TestPass123!'), role='user', is_active=True)
            db.add(user); db.commit()
            token = create_token(user.id)
        headers = {'Authorization': f'Bearer {token}'}
        saved = client.post('/check-media', files={'file': ('call.wav', wav_bytes())}, headers=headers)
        assert saved.status_code == 200
        history = client.get('/scan-history', headers=headers).json()
        assert history[0]['media_analysis']['segments'] == analysis['media_analysis']['segments']
        assert history[0]['media_analysis']['deepfake']['status'] == 'not_assessed'
