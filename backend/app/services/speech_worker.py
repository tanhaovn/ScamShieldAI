"""Keep Windows Whisper/CTranslate2 native state outside the API process."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np


def transcribe_whisper_isolated(samples, progress=None):
    if progress:
        progress('Đang nhận dạng lời nói trong tiến trình cách ly…', 0)
    with TemporaryDirectory(prefix='scam-whisper-') as folder:
        sample_path = Path(folder) / 'samples.npy'
        np.save(sample_path, samples, allow_pickle=False)
        try:
            completed = subprocess.run(
                [sys.executable, '-m', 'backend.app.services.speech_worker', str(sample_path)],
                cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=600,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
            if completed.returncode:
                raise RuntimeError('Tiến trình Whisper không xử lý được bản ghi; máy chủ vẫn hoạt động. Kiểm tra mô hình và bộ thư viện nhận dạng.')
            rows = json.loads(completed.stdout)
            if not isinstance(rows, list) or not rows:
                raise ValueError('Không nhận dạng được lời nói rõ ràng.')
            duration = len(samples) / 16000
            for row in rows:
                if not (isinstance(row.get('text'), str) and 0 <= row['start'] <= row['end'] <= duration):
                    raise ValueError('Invalid transcription timestamps')
        except (subprocess.TimeoutExpired, OSError, KeyError, TypeError) as error:
            raise RuntimeError('Chưa chép lời được bản ghi trong giới hạn xử lý; hãy thử đoạn ngắn hơn.') from error
    if progress:
        progress('Đã nhận dạng lời nói', 1)
    return rows


if __name__ == '__main__':
    from backend.app.services.media_analysis import _transcribe_whisper_inline
    pcm = np.load(sys.argv[1], allow_pickle=False)
    if pcm.ndim != 1 or len(pcm) > 180 * 16000 or not np.isfinite(pcm).all():
        raise ValueError('Invalid PCM input')
    print(json.dumps(_transcribe_whisper_inline(pcm), ensure_ascii=True))
