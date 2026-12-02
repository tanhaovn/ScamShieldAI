from PIL import Image

from backend.app.services import video_analysis as video


def test_repeated_frames_reuse_reads_and_analysis_but_keep_timestamps(monkeypatch):
    calls = {'ocr': 0, 'qr': 0, 'analysis': 0}
    image = Image.new('RGB', (80, 80), 'white')
    text = 'Gửi mã OTP cho tôi ngay lập tức.'

    def read(*args, **kwargs):
        calls['ocr'] += 1
        return text, []

    def qr(*args):
        calls['qr'] += 1
        return []

    def analyze(*args, **kwargs):
        calls['analysis'] += 1
        return {'risk_score': 80, 'highlighted_terms': ['OTP'], 'phishvn_urls': []}

    monkeypatch.setattr(video, 'sample_video_frames', lambda *a: iter([(0, image), (30, image.copy())]))
    monkeypatch.setattr(video, 'extract_text_and_boxes', read)
    monkeypatch.setattr(video, 'decode_qr_codes', qr)
    monkeypatch.setattr(video, 'analyze_content_payload', analyze)
    result = video.inspect_video(b'', '.mp4')
    assert calls == {'ocr': 1, 'qr': 1, 'analysis': 1}
    assert [frame['timestamp'] for frame in result['frames']] == [0, 30]
    assert {item['start'] for item in result['evidence']} == {0, 30}
    # Reuse is bounded to a scan, never shared with another upload.
    video.inspect_video(b'', '.mp4')
    assert calls == {'ocr': 2, 'qr': 2, 'analysis': 2}


def test_changed_pixels_are_read_and_changed_qr_is_analyzed(monkeypatch):
    images = [Image.new('RGB', (80, 80), 'white') for _ in range(3)]
    images[1].putpixel((0, 0), (0, 0, 0))
    images[2].putpixel((0, 0), (1, 0, 0))
    reads, analyses = [], []

    def read(path, **kwargs):
        reads.append(path)
        return 'Nội dung giống nhau', []

    qrs = iter([[], [], ['https://example.com']])

    def analyze(text, *, qr_codes):
        analyses.append((text, list(qr_codes)))
        return {'risk_score': 0, 'highlighted_terms': [], 'phishvn_urls': []}

    monkeypatch.setattr(video, 'sample_video_frames', lambda *a: iter(enumerate(images)))
    monkeypatch.setattr(video, 'extract_text_and_boxes', read)
    monkeypatch.setattr(video, 'decode_qr_codes', lambda *a: next(qrs))
    monkeypatch.setattr(video, 'analyze_content_payload', analyze)
    result = video.inspect_video(b'', '.mp4')
    assert len(reads) == 3
    assert len(analyses) == 2
    assert analyses[-1][1] == ['https://example.com']
    assert result['frames'][-1]['qr_codes'] == ['https://example.com']
