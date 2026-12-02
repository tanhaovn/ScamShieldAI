from types import SimpleNamespace

import numpy as np
import pytest

from backend.app.services import qwen_speech as qwen
from backend.app.services import media_analysis as media


def test_qwen_sets_vietnamese_and_preserves_actual_chunk_timestamps(monkeypatch):
    calls = []
    class Stream:
        result = SimpleNamespace(text='Chuyển 500 nghìn, gửi mã OTP.')
        def set_option(self, key, value): calls.append((key, value))
        def accept_waveform(self, rate, samples): calls.append((rate, len(samples)))
    recognizer = SimpleNamespace(create_stream=Stream, decode_stream=lambda stream: None)
    monkeypatch.setattr(qwen, 'load_recognizer', lambda: recognizer)
    monkeypatch.setattr(qwen, 'speech_chunks', lambda samples: [{'start': 16000, 'end': 48000}])
    result = qwen.transcribe(np.zeros(64000, dtype=np.float32))
    assert calls == [('language', 'Vietnamese'), (16000, 32000)]
    assert result[0]['start'] == 1 and result[0]['end'] == 3
    assert result[0]['text'] == 'Chuyển 500 nghìn, gửi mã OTP.'
    assert result[0]['needs_verification'] is True
    assert result[0]['confidence'] is None
    assert result[0]['timestamp_precision'] == 'speech_segment'


def test_no_speech_is_not_sent_to_qwen_or_returned_as_safe(monkeypatch):
    monkeypatch.setattr(qwen, 'speech_chunks', lambda samples: [])
    monkeypatch.setattr(qwen, 'load_recognizer', lambda: pytest.fail('Do not decode silence'))
    with pytest.raises(ValueError, match='Không phát hiện'):
        qwen.transcribe(np.zeros(16000, dtype=np.float32))


def test_short_speech_keeps_initial_audio_instead_of_vad_clipping(monkeypatch):
    monkeypatch.setattr(qwen, 'detect_speech_regions', lambda *a: [{'start': 10000, 'end': 30000}])
    assert qwen.speech_chunks(np.zeros(42000, dtype=np.float32)) == [{'start': 0, 'end': 42000}]


def test_missing_model_has_actionable_error(monkeypatch, tmp_path):
    monkeypatch.setattr(qwen, '_recognizer', None)
    monkeypatch.setenv('QWEN_ASR_MODEL_DIR', str(tmp_path))
    with pytest.raises(RuntimeError, match='cache_speech_model.py'):
        qwen.load_recognizer()


def test_media_uses_selected_backend_and_normalizes_quiet_audio(monkeypatch):
    monkeypatch.setenv('SPEECH_BACKEND', 'qwen3-onnx')
    expected = [{'text': 'Xin chào', 'start': 0, 'end': 1}]
    def transcribe(samples):
        assert float(np.max(samples)) == pytest.approx(.05)
        return expected
    monkeypatch.setattr(qwen, 'transcribe', transcribe)
    assert media.transcribe_media(np.ones(16000, dtype=np.float32) * .01) == expected


def test_media_does_not_silently_fall_back_to_old_model(monkeypatch):
    monkeypatch.setenv('SPEECH_BACKEND', 'qwen3-onnx')
    monkeypatch.setattr(qwen, 'transcribe', lambda samples: (_ for _ in ()).throw(RuntimeError('Qwen unavailable')))
    monkeypatch.setattr(media, 'load_speech_model', lambda: pytest.fail('Do not change recognition engine silently'))
    with pytest.raises(RuntimeError, match='Qwen unavailable'):
        media.transcribe_media(np.ones(16000, dtype=np.float32))


def test_unreliable_transcript_requires_review_instead_of_low_risk(monkeypatch):
    monkeypatch.setattr(media, 'decode_media', lambda *args: np.ones(16000, dtype=np.float32))
    monkeypatch.setattr(media, 'transcribe_media', lambda *args: [{'text': 'Đoạn chưa đọc rõ', 'start': 0, 'end': 1, 'uncertain': True}])
    monkeypatch.setattr(media, 'analyze_content_payload', lambda *args: {
        'risk_score': 0, 'analysis_breakdown': {'verdict': {}, 'components': [], 'limitations': []},
    })
    result = media.analyze_media(b'data', 'call.wav')
    assert result['risk_level'] == 'nghi_ngo'
    assert result['risk_score'] == 0
    assert result['media_analysis']['assessment_status'] == 'insufficient_evidence'
    assert result['media_analysis']['transcription_status'] == 'needs_review'
    assert any(item['key'] == 'transcription_quality' for item in result['analysis_breakdown']['components'])
