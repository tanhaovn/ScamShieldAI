"""Held-out regression cases for contextual evidence and safety advice."""
import pytest
from backend.app.services.conversation_risk import inspect_conversation


def rows(*texts):
    return [{'text': text, 'start': i * 10, 'end': (i + 1) * 10} for i, text in enumerate(texts)]


def test_reported_ceo_call_exposes_account_change_secrecy_and_bypass():
    result = inspect_conversation(rows(
        'Anh đây, em nghe rõ không? Anh đang họp với đối tác nên không tiện bật camera, có khoản thanh toán cần xử lý trong mười phút nữa.',
        'Em chuyển sang tài khoản mới anh vừa nhắn, tài khoản cũ đang bị lỗi đối chiếu chữ ký của nhà cung cấp. Sự việc này chưa công bố nên em giữ kín, không cần gọi cho ai xác nhận.',
        'Chuyển xong em chụp biên lai gửi qua cho anh nhé.',
    ))
    assert result['score'] >= 80
    assert result['scenario'] == 'payment_redirection'
    keys = {item['key'] for item in result['evidence']}
    assert {'account_change', 'secrecy', 'urgency', 'bypass'} <= keys
    changed = next(item for item in result['evidence'] if item['key'] == 'account_change')
    assert changed['start'] == 10 and 'tài khoản mới' in changed['quote']


@pytest.mark.parametrize('text', [
    'Đừng đổi tài khoản thụ hưởng khi chưa xác minh.',
    'Không bao giờ cung cấp OTP cho bất kỳ ai.',
    'Tuyệt đối không chia sẻ màn hình cho người lạ.',
    'Không nên giữ bí mật với bộ phận kế toán.',
    'Không có lệnh bắt hay yêu cầu chuyển tiền nào.',
    'Thanh toán hóa đơn theo hợp đồng đã duyệt vào tài khoản đã xác minh.',
])
def test_prevention_and_normal_business_are_not_high_risk(text):
    result = inspect_conversation(rows(text))
    assert result['score'] < 25, result


def test_safety_advice_does_not_hide_subsequent_demand_in_same_segment():
    result = inspect_conversation(rows('Không bao giờ gửi OTP cho người lạ. Nhưng bây giờ gửi mã OTP cho anh để mở khóa.'))
    assert result['score'] >= 60


def test_repetition_does_not_inflate_risk():
    one = inspect_conversation(rows('Tài khoản thụ hưởng mới.'))
    many = inspect_conversation(rows(*(['Tài khoản thụ hưởng mới.'] * 10)))
    assert one['score'] == many['score']


def test_obfuscated_credential_request_preserves_original_quote():
    text = 'Gửi m.a o.t.p cho tôi ngay lập tức.'
    result = inspect_conversation(rows(text))
    assert result['score'] >= 60
    assert any(item['quote'] == text for item in result['evidence'])
