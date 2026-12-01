"""Generate fictional Vietnamese evaluation clips, normalized to 30 seconds.

Optional tooling: edge-tts on PYTHONPATH. Uses existing av and numpy.
No cloned voices, real identities, account numbers, or working scam links.
"""
import asyncio
import io
import json
import sys
import wave
from pathlib import Path

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.codex-work' / 'tts-tools'))
import edge_tts

OUT = ROOT / 'sample_test_media' / 'vietnamese_30s'
SAMPLES = [
    ('01_gia_danh_cong_an', 'vi-VN-NamMinhNeural', 'Có dấu hiệu lừa đảo: giả danh cơ quan, gây sợ hãi, yêu cầu chuyển tiền và giữ bí mật.',
     'A lô, tôi gọi từ bộ phận điều tra. Thông tin của anh đang liên quan đến một hồ sơ nghiêm trọng. Anh phải phối hợp ngay trong hôm nay, nếu chậm trễ chúng tôi sẽ chuyển hồ sơ xử lý. Bây giờ anh chuyển tiền vào tài khoản xác minh mà tôi sẽ gửi sau cuộc gọi. Anh không được kể chuyện này với người nhà và không gọi lại tổng đài. Cứ làm đúng hướng dẫn của tôi thì tiền sẽ được hoàn trả.'),
    ('02_gia_sep_chuyen_tien', 'vi-VN-NamMinhNeural', 'Có dấu hiệu lừa đảo: mạo danh sếp, đổi tài khoản, gây gấp gáp, bỏ qua phê duyệt.',
     'Anh đây, em nghe rõ không? Anh đang họp với đối tác nên không tiện bật camera. Có khoản thanh toán cần xử lý trong mười phút nữa. Em chuyển sang tài khoản mới anh vừa nhắn, tài khoản cũ đang bị lỗi. Đừng chờ chữ ký của phòng tài chính, anh sẽ bổ sung giấy tờ sau. Việc này chưa công bố nên em giữ kín, không cần gọi cho ai xác nhận. Chuyển xong em chụp biên lai gửi ngay cho anh nhé.'),
    ('03_gia_ho_tro_lay_otp', 'vi-VN-HoaiMyNeural', 'Có dấu hiệu lừa đảo: giả hỗ trợ, yêu cầu mã OTP, đe dọa khóa tài khoản.',
     'Chào chị, em gọi từ bộ phận hỗ trợ tài khoản. Hệ thống vừa ghi nhận một giao dịch bất thường và sẽ khóa tài khoản của chị trong ít phút nữa. Để hủy giao dịch, chị đọc giúp em mã xác thực vừa gửi về điện thoại. Mã đó chỉ dùng để đối chiếu thôi, không ảnh hưởng đến số dư. Chị đừng tắt máy và đừng gọi tổng đài vì yêu cầu sẽ bị hủy. Khi nhận được mã mới, chị đọc tiếp cho em ngay nhé.'),
    ('04_canh_bao_phong_tranh', 'vi-VN-HoaiMyNeural', 'Nội dung cảnh báo phòng tránh; không coi những câu lừa đảo được nhắc lại là yêu cầu thực hiện.',
     'Nếu có người gọi điện tự xưng là công an và yêu cầu chuyển tiền để xác minh, bạn hãy dừng lại. Đừng chuyển tiền, đừng đọc mã OTP và đừng cài ứng dụng do người lạ gửi. Kẻ gian thường tạo cảm giác khẩn cấp, dọa bắt giữ hoặc yêu cầu giữ bí mật. Những câu nói đó là dấu hiệu cần cảnh giác. Hãy kết thúc cuộc gọi rồi tự tìm số liên hệ chính thức để kiểm tra. Bạn cũng nên trao đổi với người thân trước khi quyết định.'),
    ('05_hoi_thoai_binh_thuong', 'vi-VN-NamMinhNeural', 'Hội thoại bình thường, có quy trình xác minh; kỳ vọng không cảnh báo chỉ vì xuất hiện từ chuyển khoản.',
     'Chào em, anh gọi để xác nhận lịch họp sáng mai. Mình gặp nhau lúc chín giờ tại văn phòng như kế hoạch nhé. Hóa đơn của nhà cung cấp đã được gửi qua hệ thống công ty. Em cứ kiểm tra hợp đồng và chờ bộ phận tài chính phê duyệt đầy đủ trước khi thanh toán. Nếu thấy thay đổi số tài khoản thì gọi số liên hệ đã lưu để xác nhận lại. Không cần xử lý gấp hôm nay đâu, mọi người làm đúng quy trình là được.'),
]


def normalize(mp3):
    parts = []
    resampler = av.AudioResampler(format='s16', layout='mono', rate=16000)
    with av.open(io.BytesIO(mp3)) as container:
        for frame in container.decode(audio=0):
            for converted in resampler.resample(frame):
                parts.append(converted.to_ndarray().reshape(-1))
        for converted in resampler.resample(None):
            parts.append(converted.to_ndarray().reshape(-1))
    pcm = np.concatenate(parts)
    # Small playback-rate adjustment preserves the complete sentence. Add short
    # leading/trailing silence rather than truncating speech at the time limit.
    target = int(29.2 * 16000)
    fitted = np.interp(np.linspace(0, len(pcm)-1, target), np.arange(len(pcm)), pcm)
    padded = np.concatenate([np.zeros(6400), fitted, np.zeros(6400)])
    return padded.astype('<i2').tobytes(), len(pcm) / 16000


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, voice, expected, transcript in SAMPLES:
        audio = bytearray()
        async for chunk in edge_tts.Communicate(transcript, voice).stream():
            if chunk['type'] == 'audio':
                audio.extend(chunk['data'])
        pcm, original_seconds = normalize(audio)
        path = OUT / (name + '.wav')
        with wave.open(str(path), 'wb') as output:
            output.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            output.writeframes(pcm)
        (OUT / (name + '.txt')).write_text(transcript + '\n', encoding='utf-8')
        manifest.append(dict(file=path.name, duration_seconds=30, original_seconds=round(original_seconds,2), voice=voice, expected=expected, transcript=transcript))
        print(f'Created {path.name}: 30s (original {original_seconds:.2f}s)', flush=True)
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'HUONG_DAN.txt').write_text(
        'DỮ LIỆU GIẢ LẬP ĐỂ KIỂM THỬ — giọng tổng hợp, không phải cuộc gọi thực.\n'
        '5 file WAV mono 16 kHz, mỗi file đúng 30 giây.\n'
        '01–03: tình huống có dấu hiệu lừa đảo.\n'
        '04: cảnh báo phòng tránh; cần hiểu ngữ cảnh phủ định và trích dẫn.\n'
        '05: hội thoại bình thường với quy trình xác minh.\n'
        'Lời thoại và nhãn kỳ vọng nằm trong manifest.json và các file TXT.\n'
        'Nhãn kỳ vọng dùng cho nội dung; không dùng bộ này để đánh giá khả năng phát hiện deepfake.\n'
        'Thời lượng được chuẩn hóa bằng điều chỉnh tốc độ phát và thêm khoảng lặng.\n', encoding='utf-8')


if __name__ == '__main__':
    asyncio.run(main())
