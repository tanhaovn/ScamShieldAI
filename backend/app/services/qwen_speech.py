"""Local Qwen3-ASR INT8 inference on CPU, with speech-segment timestamps."""
import os
import re
from pathlib import Path
from threading import Lock

import numpy as np

from backend.app.core.config import PROJECT_ROOT

MODEL_NAME = 'Qwen3-ASR-0.6B INT8'
MODEL_DIR = PROJECT_ROOT / 'models' / 'speech' / 'sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25'
_recognizer = None
_load_lock = Lock()


def load_recognizer():
    global _recognizer
    with _load_lock:
        if _recognizer is None:
            root = Path(os.getenv('QWEN_ASR_MODEL_DIR') or MODEL_DIR)
            required = ['conv_frontend.onnx', 'encoder.int8.onnx', 'decoder.int8.onnx', 'tokenizer/vocab.json', 'tokenizer/merges.txt']
            if not (root / '.ready').exists() or not all((root / name).is_file() for name in required):
                raise RuntimeError('Chưa có trọng số Qwen3-ASR. Chạy python scripts/cache_speech_model.py --backend qwen3-onnx rồi thử lại.')
            try:
                import sherpa_onnx
                _recognizer = sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
                    conv_frontend=str(root / 'conv_frontend.onnx'), encoder=str(root / 'encoder.int8.onnx'),
                    decoder=str(root / 'decoder.int8.onnx'), tokenizer=str(root / 'tokenizer'),
                    provider='cpu', num_threads=2, sample_rate=16000, feature_dim=128,
                    max_total_len=1024, max_new_tokens=384, temperature=1e-6, seed=42,
                )
            except Exception as error:
                raise RuntimeError('Không nạp được Qwen3-ASR INT8. Kiểm tra sherpa-onnx và dung lượng RAM trống.') from error
    return _recognizer


def speech_chunks(samples):
    from faster_whisper.vad import get_speech_timestamps, VadOptions
    regions = get_speech_timestamps(samples, vad_options=VadOptions(
        threshold=0.4, min_speech_duration_ms=200, min_silence_duration_ms=600,
        max_speech_duration_s=15, speech_pad_ms=400,
    ))
    # Very short Vietnamese syllables can begin before the VAD trigger. Keep
    # the full short recording after verifying speech exists, rather than
    # clipping the initial consonants and asking ASR to guess the words.
    if regions and len(samples) <= 10 * 16000:
        return [{'start': 0, 'end': len(samples)}]
    chunks = []
    for region in regions:
        start, end = int(region['start']), min(int(region['end']), len(samples))
        if chunks and start - chunks[-1]['end'] < 16000 and end - chunks[-1]['start'] <= 15 * 16000:
            chunks[-1]['end'] = end
        else:
            chunks.append({'start': start, 'end': end})
    return chunks


def transcribe(samples, progress=None):
    chunks = speech_chunks(samples)
    if not chunks:
        raise ValueError('Không phát hiện được lời nói rõ ràng. Chưa thể đánh giá nội dung âm thanh.')
    if progress:
        progress('Đang nạp Qwen3-ASR…', 0)
    recognizer = load_recognizer()
    rows = []
    for index, chunk in enumerate(chunks):
        if progress:
            progress(f'Đang nhận dạng đoạn nói {index + 1}/{len(chunks)}…', index / len(chunks))
        start, end = chunk['start'], chunk['end']
        stream = recognizer.create_stream()
        stream.set_option('language', 'Vietnamese')
        stream.accept_waveform(16000, np.ascontiguousarray(samples[start:end], dtype=np.float32))
        recognizer.decode_stream(stream)
        if progress:
            progress(f'Đã nhận dạng {index + 1}/{len(chunks)} đoạn nói', (index + 1) / len(chunks))
        text = stream.result.text.strip()
        if text:
            rows.append({'start': round(start / 16000, 2), 'end': round(end / 16000, 2),
                         'text': text, 'uncertain': bool(re.search(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]', text)),
                         'confidence': None, 'timestamp_precision': 'speech_segment',
                         'needs_verification': bool(re.search(r'\d|\b(?:otp|cvv|triệu|nghìn|ngàn|tài khoản|mã truy cập)\b', text, re.I))})
    if not rows:
        raise ValueError('Qwen3-ASR không đọc được lời nói trong file. Hãy thử đoạn ít tiếng nền hơn.')
    return rows
