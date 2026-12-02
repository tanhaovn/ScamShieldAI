"""Speech-region detection with an isolated ONNX runtime on Windows.

Importing ONNX after scikit-learn can crash the Windows process before Python
can catch an exception. The short-lived worker imports no detector models.
Only bounded PCM samples and timestamps cross this process boundary.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np


def _detect_inline(samples):
    from faster_whisper.vad import get_speech_timestamps, VadOptions
    return get_speech_timestamps(samples, vad_options=VadOptions(
        threshold=0.4, min_speech_duration_ms=200, min_silence_duration_ms=600,
        max_speech_duration_s=15, speech_pad_ms=400,
    ))


def detect_speech_regions(samples):
    samples = np.asarray(samples, dtype=np.float32)
    if samples.ndim != 1 or len(samples) > 180 * 16000 or not np.isfinite(samples).all():
        raise ValueError('Âm thanh không hợp lệ hoặc vượt giới hạn 3 phút.')
    if os.name != 'nt':
        return _detect_inline(samples)
    with TemporaryDirectory(prefix='scam-vad-') as folder:
        sample_path = Path(folder) / 'samples.npy'
        np.save(sample_path, samples, allow_pickle=False)
        try:
            result = subprocess.run(
                [sys.executable, '-m', 'backend.app.services.speech_vad', str(sample_path)],
                cwd=Path(__file__).resolve().parents[3], capture_output=True,
                timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if result.returncode:
                raise RuntimeError('Không khởi tạo được bộ nhận diện vùng lời nói trong tiến trình cách ly.')
            regions = json.loads(result.stdout)
            if not isinstance(regions, list):
                raise ValueError('Invalid speech-region result')
            previous_end = 0
            for region in regions:
                start, end = region['start'], region['end']
                if not (isinstance(start, int) and isinstance(end, int) and previous_end <= start < end <= len(samples)):
                    raise ValueError('Invalid speech-region timestamps')
                previous_end = end
            return regions
        except (subprocess.TimeoutExpired, OSError, ValueError, KeyError, TypeError) as error:
            raise RuntimeError('Chưa xác định được vùng lời nói; hãy thử lại với bản ghi ngắn và rõ hơn.') from error


if __name__ == '__main__':
    pcm = np.load(sys.argv[1], allow_pickle=False)
    if pcm.ndim != 1 or len(pcm) > 180 * 16000 or not np.isfinite(pcm).all():
        raise ValueError('Invalid PCM input')
    print(json.dumps(_detect_inline(pcm)))
