from email.message import EmailMessage
from backend.app.services.email_analysis import analyze_email


def test_eml_extracts_html_links_without_running_html_or_trusting_auth_headers():
    message = EmailMessage()
    message['From'] = 'Kế toán <accounting@example.com>'
    message['Reply-To'] = 'other@unrelated.example'
    message['Subject'] = 'Hóa đơn cần xác minh'
    message['Authentication-Results'] = 'mail.example.com; spf=pass; dkim=pass; dmarc=pass'
    message.set_content('Gửi hóa đơn đính kèm.')
    message.add_alternative('<p>Mời xem <a href="https://example.com/invoice">hóa đơn</a></p><script>OTP secret</script>', subtype='html')
    result = analyze_email(message.as_bytes())
    assert 'https://example.com/invoice' in result['extracted_text']
    assert 'OTP secret' not in result['extracted_text']
    assert result['email_analysis']['authentication_status'] == 'not_verified'
    assert result['risk_score'] >= 25
    assert any('Reply-To' in finding for finding in result['email_analysis']['findings'])


def test_executable_attachment_is_metadata_only_and_needs_review():
    message = EmailMessage()
    message['From'] = 'sender@example.com'
    message['Subject'] = 'Báo cáo'
    message.set_content('File báo cáo')
    message.add_attachment(b'MZ not executed', maintype='application', subtype='octet-stream', filename='report.exe')
    result = analyze_email(message.as_bytes())
    assert result['risk_score'] >= 40
    assert result['email_analysis']['attachments'][0]['filename'] == 'report.exe'
    assert 'MZ not executed' not in result['extracted_text']
