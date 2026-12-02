"""Regression for Windows DLL import-order crashes at the real process boundary."""
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from backend.app.services import media_analysis as media
from backend.app.services import speech_vad


@pytest.mark.skipif(os.name != 'nt', reason='Windows native-runtime import order')
def test_vad_after_sklearn_does_not_crash_the_detector_process():
    code = (
        'import sklearn.ensemble; import numpy as np; '
        'from backend.app.services.speech_vad import detect_speech_regions; '
        'assert detect_speech_regions(np.zeros(16000, dtype=np.float32)) == []; '
        'print("vad-after-sklearn-ok")'
    )
    result = subprocess.run([sys.executable, '-X', 'faulthandler', '-c', code],
                            cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=45)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    assert b'vad-after-sklearn-ok' in result.stdout


@pytest.mark.parametrize('samples', [np.zeros((2, 16)), np.array([np.nan]), np.zeros(180 * 16000 + 1)])
def test_vad_rejects_invalid_pcm_before_starting_worker(samples):
    with pytest.raises(ValueError):
        speech_vad.detect_speech_regions(samples)


@pytest.mark.skipif(os.name != 'nt', reason='Windows VAD isolation')
def test_whisper_uses_isolated_vad_and_preserves_clip_timestamps(monkeypatch):
    monkeypatch.setenv('SPEECH_BACKEND', 'whisper')
    monkeypatch.setattr(speech_vad, 'detect_speech_regions', lambda samples: [{'start': 8000, 'end': 16000}])
    def transcribe(samples, **kwargs):
        assert kwargs['vad_filter'] is False
        assert kwargs['clip_timestamps'] == [.5, 1.0]
        return [SimpleNamespace(start=.5, end=1., text='Xin chào', no_speech_prob=.1, avg_logprob=-.1)], None
    monkeypatch.setattr(media, 'load_speech_model', lambda: SimpleNamespace(transcribe=transcribe))
    result = media._transcribe_whisper_inline(np.ones(16000, dtype=np.float32))
    assert result[0]['start'] == .5
    assert result[0]['end'] == 1.


@pytest.mark.skipif(os.name != 'nt', reason='Windows ASR isolation')
def test_whisper_uses_worker_instead_of_loading_native_model_in_api(monkeypatch):
    from backend.app.services import speech_worker
    monkeypatch.setenv('SPEECH_BACKEND', 'whisper')
    expected = [{'text': 'Xin chào', 'start': 0., 'end': 1.}]
    monkeypatch.setattr(speech_worker, 'transcribe_whisper_isolated', lambda samples, progress=None: expected)
    monkeypatch.setattr(media, 'load_speech_model', lambda: pytest.fail('Do not load CTranslate2 in API process'))
    assert media.transcribe_media(np.ones(16000, dtype=np.float32)) == expected


def test_whisper_worker_native_failure_returns_error_without_killing_api(monkeypatch):
    from backend.app.services import speech_worker
    monkeypatch.setattr(speech_worker.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=1))
    with pytest.raises(RuntimeError, match='máy chủ vẫn hoạt động'):
        speech_worker.transcribe_whisper_isolated(np.zeros(16000, dtype=np.float32))
