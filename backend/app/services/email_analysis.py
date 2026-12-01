"""Parse uploaded EML locally. Uploaded Authentication-Results are untrusted."""
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from html.parser import HTMLParser
from urllib.parse import urlsplit

from backend.app.services.analysis import analyze_content_payload


class VisibleEmailText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.links, self.hidden = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.hidden += 1
        if tag == 'a' and not self.hidden:
            for name, value in attrs:
                if name == 'href' and value and urlsplit(value).scheme in {'http', 'https'}:
                    self.links.append(value[:2048])

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def _domain(address):
    return address.rsplit('@', 1)[-1].lower() if '@' in address else ''


def analyze_email(data):
    message = BytesParser(policy=policy.default).parsebytes(data)
    if not message.get('From') or not (message.get('Subject') or message.is_multipart() or message.get_payload()):
        raise ValueError('File EML cần có người gửi và nội dung email hợp lệ.')
    content, attachments, links = [], [], []
    for index, part in enumerate(message.walk()):
        if index >= 100:
            raise ValueError('Email có quá nhiều phần MIME; tối đa 100 phần.')
        filename = part.get_filename()
        if filename or part.get_content_disposition() == 'attachment':
            attachments.append({'filename': str(filename or '(không tên)')[:255], 'content_type': part.get_content_type()})
            continue
        if part.get_content_type() not in {'text/plain', 'text/html'}:
            continue
        try:
            decoded = part.get_content()
        except (LookupError, UnicodeError):
            decoded = (part.get_payload(decode=True) or b'').decode('utf-8', errors='replace')
        if not isinstance(decoded, str):
            continue
        if part.get_content_type() == 'text/html':
            parser = VisibleEmailText()
            parser.feed(decoded[:100000])
            content.append(' '.join(parser.text))
            links.extend(parser.links)
        else:
            content.append(decoded[:20000])
    subject = str(message.get('Subject', ''))[:1000]
    text = '\n'.join([subject, *content, *dict.fromkeys(links)])[:20000]
    result = analyze_content_payload(text)
    senders = getaddresses(message.get_all('From', []))
    replies = getaddresses(message.get_all('Reply-To', []))
    sender_domain = _domain(senders[0][1]) if senders else ''
    reply_domain = _domain(replies[0][1]) if replies else ''
    findings, score = [], 0
    if len(senders) != 1:
        findings.append('Header From chứa nhiều địa chỉ hoặc không xác định được một người gửi.')
        score = 25
    if sender_domain and reply_domain and reply_domain != sender_domain:
        findings.append(f'Reply-To khác miền người gửi: {sender_domain} → {reply_domain}. Có thể là chuyển hướng trả lời; cần xác minh.')
        score = max(score, 25)
    dangerous = ('.exe', '.scr', '.js', '.vbs', '.lnk', '.bat', '.cmd', '.docm', '.xlsm', '.iso')
    if any(item['filename'].lower().endswith(dangerous) for item in attachments):
        findings.append('Có tệp đính kèm thực thi hoặc hỗ trợ macro; chưa mở hay quét nội dung tệp.')
        score = max(score, 40)
    # These headers can be freely edited inside an uploaded EML. Do not use
    # spf=pass/dkim=pass to declare the sender authenticated.
    declared_auth = [str(value)[:2000] for value in message.get_all('Authentication-Results', [])][:5]
    result['email_analysis'] = {'subject': subject, 'from': str(message.get('From', ''))[:1000],
        'reply_to': str(message.get('Reply-To', ''))[:1000], 'attachments': attachments,
        'findings': findings, 'header_score': score, 'authentication_status': 'not_verified',
        'declared_authentication_results': declared_auth,
        'limitations': ['Chưa xác minh chữ ký DKIM/SPF/DMARC; header trong file tải lên có thể bị sửa.',
                        'Không mở tệp đính kèm, không tải ảnh ngoài hoặc thực thi HTML trong email.']}
    if score > result['risk_score']:
        result['risk_score'] = score
        result['risk_level'] = 'nguy_hiem' if score >= 60 else 'nghi_ngo'
        result['suggested_action'] = 'Không trả lời hoặc mở tệp lạ trước khi xác minh người gửi qua kênh đã biết.'
        result['explanation'] = '\n'.join(findings)
    breakdown = result['analysis_breakdown']
    breakdown['components'].append({'key': 'email_headers', 'title': 'Người gửi và tệp đính kèm email',
        'score': score, 'status': 'warning' if findings else 'info', 'status_label': 'Cần xác minh',
        'summary': 'Đọc cấu trúc email; chưa xác thực người gửi.', 'findings': findings})
    breakdown['limitations'].extend(result['email_analysis']['limitations'])
    breakdown['verdict'].update(score=result['risk_score'], level=result['risk_level'], reason=result['explanation'], headline=result['suggested_action'])
    return result
