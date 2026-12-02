"""Evaluate local synthetic speech fixtures through the real ASR/risk pipeline.

These are regression fixtures, not independent field-accuracy measurements.
No downloads, model fitting, or external requests are required with cached ASR.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.services.analysis import analyze_content_payload
from backend.app.services.media_analysis import analyze_media
from backend.app.risk.text_normalizer import remove_vietnamese_diacritics


EXPECTED = {
    '01_gia_danh_cong_an.wav': 'nguy_hiem',
    '02_gia_sep_chuyen_tien.wav': 'nguy_hiem',
    '03_gia_ho_tro_lay_otp.wav': 'nguy_hiem',
    '04_canh_bao_phong_tranh.wav': 'an_toan',
    '05_hoi_thoai_binh_thuong.wav': 'an_toan',
}


def word_errors(reference, hypothesis):
    def words(text):
        return re.findall(r'\w+', remove_vietnamese_diacritics(text).lower())
    reference, hypothesis = words(reference), words(hypothesis)
    previous = list(range(len(hypothesis) + 1))
    for index, word in enumerate(reference, 1):
        current = [index]
        for col, other in enumerate(hypothesis, 1):
            current.append(min(current[-1] + 1, previous[col] + 1,
                               previous[col - 1] + (word != other)))
        previous = current
    return previous[-1], len(reference)


def evaluate(*, transcript_only=False):
    folder = ROOT / 'sample_test_media/vietnamese_30s'
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    rows = []
    for sample in manifest:
        filename = sample['file']
        started = time.monotonic()
        row = {'file': filename, 'expected': EXPECTED[filename]}
        try:
            if transcript_only:
                result = analyze_content_payload(sample['transcript'])
            else:
                result = analyze_media((folder / filename).read_bytes(), filename)
                transcript = ' '.join(s['text'] for s in result['media_analysis']['segments'])
                errors, count = word_errors(sample['transcript'], transcript)
                row.update(transcript=transcript, word_errors=errors, reference_words=count,
                           word_error_rate=errors / max(count, 1))
            row.update(score=result['risk_score'], actual=result['risk_level'],
                       passed=result['risk_level'] == row['expected'])
        except Exception as error:
            row.update(passed=False, error=f'{type(error).__name__}: {error}')
        row['seconds'] = round(time.monotonic() - started, 2)
        rows.append(row)
        print(json.dumps(row, ensure_ascii=True), flush=True)
    report = {
        'scope': 'Synthetic regression fixtures used for debugging; not independent field accuracy.',
        'mode': 'reference_transcripts' if transcript_only else 'real_local_asr',
        'speech_backend': os.getenv('SPEECH_BACKEND', 'whisper'),
        'total': len(rows), 'passed': sum(row['passed'] for row in rows),
        'errors': sum('error' in row for row in rows), 'rows': rows,
    }
    if not transcript_only:
        report['word_error_rate_without_diacritics'] = (
            sum(row.get('word_errors', 0) for row in rows)
            / max(sum(row.get('reference_words', 0) for row in rows), 1)
        ) if any('reference_words' in row for row in rows) else None
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--transcript-only', action='store_true')
    parser.add_argument('--out', type=Path, default=ROOT / '.codex-work/accuracy-media.json')
    args = parser.parse_args()
    report = evaluate(transcript_only=args.transcript_only)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"passed={report['passed']}/{report['total']}; errors={report['errors']}")
    raise SystemExit(0 if report['passed'] == report['total'] else 1)
