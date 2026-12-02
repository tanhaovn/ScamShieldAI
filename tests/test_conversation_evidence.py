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


@pytest.mark.parametrize('text', [
    'Nếu thấy thay đổi số tài khoản thì gọi số liên hệ đã lưu để xác nhận lại.',
    'Nếu có tài khoản nhận tiền mới thì liên hệ số chính thức để xác minh.',
    'Không cần xử lý gấp hôm nay đâu, mọi người làm đúng quy trình là được.',
])
def test_known_contact_verification_and_negated_urgency_are_safe(text):
    result = inspect_conversation(rows(text))
    assert result['score'] < 25, result
    assert not result['evidence']


def test_investigation_transfer_to_verification_account_is_high_risk():
    result = inspect_conversation(rows(
        'Tôi gọi từ bộ phận điều tra. Bây giờ anh chuyển tiền vào tài khoản xác minh mà tôi sẽ gửi sau cuộc gọi. Không gọi lại tổng đài.',
    ))
    assert result['score'] >= 60
    assert {'authority', 'safe_account', 'secrecy'} <= {item['key'] for item in result['evidence']}


@pytest.mark.parametrize('text', [
    'Nếu thấy thay đổi số tài khoản thì gọi số tôi vừa gửi để xác nhận. Chuyển tiền gấp, giữ bí mật.',
    'Nếu thấy thay đổi số tài khoản thì gọi số đã lưu để xác nhận. Nhưng bây giờ gửi mã OTP cho tôi.',
    'Nếu không chuyển tiền gấp thì tài khoản sẽ bị khóa. Tôi là công an.',
])
def test_verification_advice_cannot_mask_separate_malicious_demands(text):
    result = inspect_conversation(rows(text))
    assert result['score'] >= 60, result
