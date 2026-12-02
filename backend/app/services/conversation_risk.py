"""Timestamped social-engineering evidence, not speaker identity verification."""
import re

from backend.app.risk.text_normalizer import normalize_for_scam_detection


def normalized(text):
    return normalize_for_scam_detection(text).normalized_ascii


# A payment alone is ordinary business. Dangerous combinations, not repetition,
# determine escalation. Quotes remain the original ASR/OCR text.
RULES = (
    ('urgency', 'Gây áp lực thời gian', r'\b(gap|ngay lap tuc|lam ngay|ngay bay gio|trong (?:vong )?(?:\d+|vai|nam|muoi|muoi lam|hai muoi|ba muoi) (?:phut|gio)|truoc (?:\d+|muoi|nam) gio)\b', 'Thời hạn gấp khiến người nhận dễ bỏ qua bước xác minh.', 12),
    ('authority', 'Tự nhận thẩm quyền hoặc vai người quen', r'\b(toi la (?:sep|giam doc|cong an|canh sat|dieu tra vien)|(?:lenh|chi dao) (?:cua )?(?:sep|giam doc)|anh (?:la (?:sep|giam doc)|dang hop)|(?:bo cong an|vien kiem sat|co quan dieu tra|bo phan dieu tra)|(?:me|bo) oi con)\b', 'Chức vụ hoặc vai người quen trong lời nói chưa chứng minh danh tính người gọi.', 12),
    ('secrecy', 'Giữ bí mật hoặc ngăn xác minh', r'\b(giu (?:bi mat|kin)|khong (?:duoc )?(?:noi|bao|ke) (?:cho|voi) ai|dung goi (?:lai|cho)|khong (?:(?:duoc|can) )?goi(?: dien)?(?: lai| cho ai)?|chi (?:anh|em|hai nguoi) biet)\b', 'Giữ kín yêu cầu hoặc ngăn gọi xác nhận làm mất cơ hội phát hiện giả danh.', 20),
    ('account_change', 'Đổi tài khoản thụ hưởng', r'\b(?:(?:doi|thay doi|cap nhat) (?:so )?tai khoan(?: nhan tien| thu huong)?|tai khoan (?:nhan tien |thu huong )?moi|(?:chuyen|thanh toan).{0,35}sang (?:so )?tai khoan|tai khoan (?:cu|dang dung).{0,35}(?:loi|bao tri))\b', 'Yêu cầu chuyển sang tài khoản khác là dấu hiệu chuyển hướng thanh toán; phải gọi đầu mối đã biết để xác nhận.', 25),
    ('bypass', 'Bỏ bước phê duyệt hoặc xác nhận', r'\b(?:(?:bo qua|khong can|khoi can) (?:buoc )?(?:phe duyet|duyet|xac minh|quy trinh|xac nhan)|khong can (?:goi|hoi).{0,35}(?:xac nhan|xac minh)|(?:lam|chuyen) truoc.{0,30}(?:duyet|giay to|ho so) sau)\b', 'Bỏ kiểm soát trước giao dịch làm tăng nguy cơ mất tiền; xác minh độc lập trước khi chuyển.', 25),
    ('credentials', 'Yêu cầu thông tin truy cập', r'\b(?:doc|gui|cung cap|dua|cho toi|cho anh|cho em|(?<!dang )nhap)\b[^.!?;]{0,65}?\b(?:otp|mat khau|ma truy cap|ma xac thuc|ma xac nhan|cvv)\b', 'Yêu cầu OTP, mật khẩu hoặc mã truy cập có thể dẫn đến chiếm tài khoản.', 35),
    ('threat', 'Đe dọa pháp lý hoặc tạo tình huống khẩn cấp', r'\b(?:lenh bat|bat tam giam|rua tien|chung minh trong sach|tai khoan (?:se )?bi khoa|phong toa|cap cuu|tai nan)\b', 'Đe dọa pháp lý hoặc tình huống cấp cứu thường được dùng để làm người nghe hoảng loạn và chuyển tiền vội.', 18),
    ('remote_access', 'Yêu cầu cài ứng dụng điều khiển hoặc chia sẻ màn hình', r'\b(?:cai|tai|mo)\b.{0,35}\b(?:anydesk|teamviewer|ung dung ho tro|ung dung tu xa)|\bchia se man hinh\b', 'Bật chia sẻ màn hình hoặc cài ứng dụng điều khiển từ xa sẽ làm lộ toàn bộ mã OTP và ứng dụng ngân hàng.', 28),
    ('app_sideload', 'Dụ cài file ứng dụng (.apk) hoặc cập nhật VNeID/dịch vụ công qua link lạ', r'\b(?:cap nhat|tich hop|kich hoat|동 bộ|dong bo).{0,40}\b(?:dinh danh|vneid|muc 2|bao hiem xa hoi|giay phep lai xe|thue)|\b(?:tai|cai|cai dat)\b.{0,35}\b(?:file apk|ung dung|app)\b.{0,35}\b(?:cong dich vu|dich vu cong|vneid|thue|dien luc|congan|cong an)', 'Công an, Thuế, BHXH và Điện lực không bao giờ gọi điện hướng dẫn tải file .apk hay cập nhật định danh qua đường link gửi riêng.', 38),
    ('safe_account', 'Yêu cầu chuyển tiền vào “tài khoản tạm giữ / tài khoản an toàn” để điều tra', r'\b(?:tai khoan (?:tam giu|an toan|bao mat|nghiep vu|co quan dieu tra)|ke khai tai san|xac minh nguon tien)\b|\bchuyen (?:tien|khoan)\b[^.!?]{0,70}\btai khoan xac minh\b', 'Cơ quan Công an/Viện kiểm sát tuyệt đối không có “tài khoản tạm giữ” hay yêu cầu người dân chuyển tiền để chứng minh trong sạch.', 42),
    ('fake_refund_fee', 'Dọa tự động trừ phí hội viên/bảo hiểm hoặc yêu cầu chuyển khoản để hủy gói', r'\b(?:huy (?:the |goi )?(?:hoi vien|vip|bao hiem)|tu dong tru tien hang thang|hoan phi van chuyen|giao hang khong thanh cong.{0,45}chuyen khoan)\b', 'Thủ đoạn giả nhân viên giao hàng/sàn thương mại điện tử dọa trừ tiền tự động mỗi tháng để lừa nạn nhân chuyển khoản hoặc nhập mã xác thực.', 32),
    ('emergency_borrow', 'Giả người quen báo tin cấp cứu/bệnh viện hoặc việc gấp để hỏi mượn tiền lớn', r'\b(?:benh vien|phau thuat|cap cuu|nhap vien)\b[\s\S]{0,160}?\b(?:can (?:1|mot) so tien|thieu \d+\s*(?:tr|trieu)|muon|vay|chuyen (?:giup|ho))', 'Kẻ gian chiếm đoạt (hack) tài khoản mạng xã hội hoặc lập nick giống hệt người quen, viện cớ người nhà nằm viện/phẫu thuật để hỏi vay hoặc nhờ chuyển khoản gấp.', 68),
    ('job_lure', 'Mồi chào việc làm tại nhà thu nhập cao và dẫn dụ sang Zalo/Telegram riêng', r'\b(?:kiem tien tai nha|viec nhe luong cao|dam bao thu nhap)\b[\s\S]{0,180}?\b(?:zalo\s*id|zalo\.me|t\.me|telegram|\d+\s*(?:k|tr|trieu))', 'Tin nhắn tuyển dụng việc nhẹ lương cao gửi hàng loạt để dẫn nạn nhân vào nhóm làm nhiệm vụ nạp tiền lừa đảo.', 65),
    ('evasive_call', 'Viện cớ sóng yếu, ồn hoặc bận họp không tiện nghe máy/bật camera rõ', r'\b(?:mang yeu|song yeu|on qua|khong nghe ro|khong tien bat camera|khong tien noi chuyen|tat may truoc)\b', 'Trong các cuộc gọi giả danh người thân/lãnh đạo (kể cả cuộc gọi cắt ghép giọng nói/video Deepfake), kẻ gian thường lấy cớ mạng yếu hoặc bận họp để ngắt máy nhanh và ép chuyển khoản qua tin nhắn.', 14),
)

PAYMENT = re.compile(r'\b(?:chuyen tien|chuyen khoan|chuyen (?:gap |sang |vao )|thanh toan|nop tien|nop phat|dong phi|dat coc)\b')
NEGATION = re.compile(r'\b(?:khong bao gio|tuyet doi khong|khong nen|khong duoc|khong can|khong yeu cau|dung|tranh)\s+(?:(?:dang nhap|dang|doi|thay doi|hay|hoac|gui|doc|cung cap|chia se|nhap|chuyen|thanh toan|lam theo|yeu cau|tu y|viec|de nghi|cai|tai|bo qua)\s+){0,6}$')


def _preventive(text, start):
    # Scope negation to the matching clause, not a whole ASR segment.
    # Conditional threats ("nếu chị không chuyển khoản...") are coercive demands, NOT safety advice!
    sentence = re.split(r'[.!?\n]|\b(?:nhung|tuy nhien|con bay gio)\b', text[:start])[-1][-180:]
    before = sentence.split(';')[-1].split(',')[-1][-100:]
    if re.search(r'\bneu\b[^.!?;,\n]{0,30}\bkhong\s+', sentence[-80:]):
        return False
    # A conditional instruction to verify a changed account through an already
    # known contact is advice, not a request to redirect a payment. Inspect only
    # this sentence so subsequent demands cannot inherit its safe context.
    after = re.split(r'[.!?\n;]|\b(?:nhung|tuy nhien|con bay gio)\b', text[start:])[0]
    if (
        re.search(r'\bneu (?:thay |co |phat hien )?$', before)
        and re.search(r'\b(?:goi|lien he)\b.{0,65}\b(?:da luu|da biet|quen thuoc|chinh thuc)\b.{0,40}\b(?:xac nhan|xac minh)\b', after)
    ):
        return True
    if re.search(r'\bkhong (?:can|nen|duoc) (?:xu ly|thuc hien|lam|chuyen tien|thanh toan)\s*$', before):
        return True
    if re.search(r'\b(?:tu xung|gia danh|mao danh)\s+(?:la\s+|nguoi\s+|can bo\s+)?$', before):
        return True
    if re.search(r'\b(?:canh bao an toan|canh bao lua dao|phong tranh lua dao|khuyen cao)\b', sentence) and 'khong' in sentence:
        return True
    return bool(NEGATION.search(before) or re.search(r'\b(?:khong|chua)\s+(?:co\s+)?$', before))


def inspect_conversation(segments):
    evidence, payments = [], []
    for index, segment in enumerate(segments):
        original = segment.get('text', '').strip()
        text = normalized(original)
        base = {'start': segment.get('start', 0), 'end': segment.get('end', 0),
                'segment_index': index, 'quote': original[:2000], 'source': segment.get('source', 'speech')}
        for match in PAYMENT.finditer(text):
            if not _preventive(text, match.start()):
                payments.append({**base, 'key': 'payment', 'title': 'Yêu cầu chuyển tiền / thanh toán',
                                 'reason': 'Đối chiếu người nhận và mục đích thanh toán; yêu cầu này riêng lẻ chưa chứng minh lừa đảo.',
                                 'weight': 0, 'severity': 'info', 'matched_text': match.group()})
                break
        for key, title, pattern, reason, weight in RULES:
            hits = [match for match in re.finditer(pattern, text) if not _preventive(text, match.start())]
            if not hits:
                continue
            evidence.append({**base, 'key': key, 'title': title, 'reason': reason,
                             'weight': weight, 'severity': 'high' if weight >= 25 else 'medium',
                             'matched_text': hits[0].group()})
    weights = {item['key']: item['weight'] for item in evidence}
    keys = set(weights)
    # Standalone 'evasive_call' ("mạng yếu quá", "không tiện bật camera") without any
    # other pressure/payment/credential cue is benign conversation context.
    if keys == {'evasive_call'} and not payments:
        evidence = []
        weights = {}
        keys = set()
    score = min(92, sum(weights.values()))
    sensitive = bool({'credentials', 'account_change', 'bypass', 'remote_access', 'app_sideload', 'safe_account', 'fake_refund_fee'} & keys)
    if (sensitive and len(keys) >= 2) or (payments and {'urgency', 'authority'} <= keys):
        score = max(score, 65)
    if payments and 'evasive_call' in keys and ({'urgency', 'authority', 'account_change', 'secrecy'} & keys):
        score = max(score, 72)
    if payments and 'account_change' in keys and {'secrecy', 'bypass'} & keys:
        score = max(score, 85)
    if payments and 'threat' in keys and 'authority' in keys:
        score = max(score, 80)
    if {'app_sideload', 'safe_account'} & keys:
        score = max(score, 72)
    if {'emergency_borrow', 'job_lure'} & keys:
        score = max(score, 72)
    if 'fake_refund_fee' in keys and (payments or 'urgency' in keys or 'credentials' in keys):
        score = max(score, 68)
    if 'credentials' in keys:
        score = max(score, 60)
    if score >= 25:
        evidence.extend(payments)
    evidence.sort(key=lambda item: (item['start'], -item['weight']))
    scenario = (
        'payment_redirection' if 'account_change' in keys else
        'credential_theft' if ('credentials' in keys or 'app_sideload' in keys or 'remote_access' in keys) else
        'impersonation' if (('authority' in keys or 'safe_account' in keys or 'evasive_call' in keys or 'emergency_borrow' in keys) and score >= 60) else
        'social_engineering' if score >= 25 else 'none'
    )
    severity = 'critical' if score >= 80 else 'high' if score >= 60 else 'medium' if score >= 25 else 'low'
    return {'score': score, 'evidence': evidence[:60], 'scenario': scenario,
            'severity': severity, 'signal_count': len(keys), 'score_kind': 'risk_indicator_not_probability',
            'decision': 'hold_for_verification' if score >= 25 else 'review',
            'policy_status': 'Dấu hiệu được đối chiếu từ nội dung; chưa xác minh người gọi hoặc vi phạm quy trình nội bộ doanh nghiệp.'}
