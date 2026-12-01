import io
from PIL import Image

from backend.app.services import video_analysis as video
from backend.app.services import media_analysis as media


def make_video():
    import av
    import numpy as np
    output = io.BytesIO()
    with av.open(output, 'w', format='matroska') as container:
        stream = container.add_stream('mpeg4', rate=1)
        stream.width = stream.height = 64
        stream.pix_fmt = 'yuv420p'
        for index in range(5):
            frame = av.VideoFrame.from_ndarray(np.full((64, 64, 3), index * 30, dtype=np.uint8), format='rgb24')
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return output.getvalue()


def test_real_video_sampler_returns_presentation_times_and_bounded_images():
    frames = list(video.sample_video_frames(make_video(), '.mkv'))
    assert 1 <= len(frames) <= video.MAX_FRAMES
    assert frames[0][0] == 0
    assert all(max(image.size) <= 960 for _, image in frames)
    assert [t for t, _ in frames] == sorted(t for t, _ in frames)


def test_video_without_audio_still_reports_visual_evidence(monkeypatch):
    text = 'Nhập mã OTP ngay lập tức để mở khóa tài khoản.'
    monkeypatch.setattr(video, 'extract_text_and_boxes', lambda *a, **kw: (text, []))
    monkeypatch.setattr(video, 'decode_qr_codes', lambda *a: [])
    result = media.analyze_media(make_video(), 'silent.mkv')
    report = result['media_analysis']
    assert result['risk_level'] == 'nguy_hiem'
    assert report['assessment_status'] == 'partial'
    assert report['video']['frames']
    assert any(item['source'] == 'video_frame' for item in report['conversation']['evidence'])
    assert report['deepfake']['status'] == 'not_assessed'


def test_frames_do_not_invent_deepfake_findings(monkeypatch):
    monkeypatch.setattr(video, 'sample_video_frames', lambda *a: iter([(2, Image.new('RGB', (80, 80)))]))
    monkeypatch.setattr(video, 'extract_text_and_boxes', lambda *a, **kw: ('Hẹn bạn ngày mai.', []))
    monkeypatch.setattr(video, 'decode_qr_codes', lambda *a: [])
    result = video.inspect_video(b'', '.mp4')
    assert result['score'] < 25
    assert not result['evidence']
    assert 'data:image/jpeg;base64,' in result['frames'][0]['thumbnail']
