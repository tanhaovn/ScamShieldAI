import http.client
import gzip
import socket
import time
from copy import deepcopy
from pathlib import Path

import pytest

from backend.app.services import web_inspection as web
from backend.app.services import url_analysis


def dns(*addresses):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)) for address in addresses]


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "192.168.1.2", "169.254.169.254", "::1", "::ffff:127.0.0.1", "0.0.0.0", "100.64.0.1"])
def test_private_and_reserved_addresses_are_blocked(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: dns(address))
    with pytest.raises(web.InspectionError):
        web.public_target("https://example.com/")


def test_mixed_public_private_dns_is_blocked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: dns("93.184.216.34", "127.0.0.1"))
    with pytest.raises(web.InspectionError):
        web.public_target("https://example.com/")


def test_unicode_paths_are_encoded_without_changing_query_delimiters(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: dns("93.184.216.34"))
    url, host, port, address = web.public_target("https://example.com/kiểm-tra?q=tiền&x=1#fragment")
    assert url == "https://example.com/ki%E1%BB%83m-tra?q=ti%E1%BB%81n&x=1"
    assert (host, port, address) == ("example.com", 443, "93.184.216.34")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.com", "https://user:pass@example.com", "https://example.com:8080", "https://example.com\\@127.0.0.1", "https://example.com/\r\nHost:x"])
def test_invalid_transports_rejected_before_dns(monkeypatch, url):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("DNS should not be called"))
    with pytest.raises(web.InspectionError):
        web.public_target(url)


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"hello"):
        self.status, self.headers, self.body = status, headers or {}, body

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def getheaders(self):
        return list(self.headers.items())

    def read(self, size):
        part, self.body = self.body[:size], self.body[size:]
        return part


def test_connection_is_pinned_and_redirect_to_private_ip_blocked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: dns("127.0.0.1" if host == "internal.test" else "93.184.216.34"))
    sockets = []
    monkeypatch.setattr(socket, "create_connection", lambda target, **k: sockets.append(target))
    class Connection:
        def __init__(self, host, port, **kwargs):
            assert host == "example.com"
        def request(self, *args, **kwargs):
            self._create_connection()
        def getresponse(self):
            return FakeResponse(302, {"Location": "http://internal.test/secret"})
        def close(self):
            pass
    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    with pytest.raises(web.InspectionError):
        web.fetch_public("https://example.com", time.monotonic() + 10)
    assert sockets == [("93.184.216.34", 443)]


@pytest.mark.parametrize("agent_header,accept_header", [("user-agent", "accept"), ("User-Agent", "Accept"), ("USER-AGENT", "ACCEPT")])
def test_browser_headers_replace_defaults_without_duplicates(monkeypatch, agent_header, accept_header):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: dns("93.184.216.34"))
    sent = {}
    class Connection:
        def __init__(self, *a, **k): pass
        def request(self, method, path, headers):
            sent.update(headers)
        def getresponse(self):
            return FakeResponse(200, {"Content-Type": "text/css"}, b"body{color:red}")
        def close(self): pass
    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    response = web.fetch_public("https://example.com/style.css", time.monotonic() + 10, headers={
        agent_header: "Browser test agent", accept_header: "text/css,*/*;q=0.1",
        "Referer": "https://example.com/", "Host": "internal.test", "Cookie": "private=secret",
    })
    normalized = [name.lower() for name in sent]
    assert len(normalized) == len(set(normalized))
    assert sent["user-agent"] == "Browser test agent"
    assert sent["accept"] == "text/css,*/*;q=0.1"
    assert sent["referer"] == "https://example.com/"
    assert "host" not in normalized and "cookie" not in normalized
    assert response["content_type"] == "text/css"


@pytest.mark.parametrize("oversized", [False, True])
def test_compressed_response_is_bounded_after_decompression(monkeypatch, oversized):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: dns("93.184.216.34"))
    content = b"x" * (web.MAX_BODY + 1) if oversized else b"<h1>Rendered content</h1>"
    class Connection:
        def __init__(self, *a, **k): pass
        def request(self, *a, **k): pass
        def getresponse(self):
            return FakeResponse(200, {"Content-Encoding": "gzip", "Content-Type": "text/html"}, gzip.compress(content))
        def close(self): pass
    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    if oversized:
        with pytest.raises(web.InspectionError):
            web.fetch_public("https://example.com", time.monotonic() + 10)
    else:
        assert web.fetch_public("https://example.com", time.monotonic() + 10)["body"] == content


def document(html, url="https://example.com/"):
    return {"url": url, "body": html.encode(), "content_type": "text/html; charset=utf-8", "status": 200, "redirects": []}


def test_reads_vietnamese_content_and_sensitive_forms(monkeypatch):
    monkeypatch.setattr(web, "fetch_public", lambda *a: document('<title>Xác minh tài khoản</title><script>secret instructions</script><style>hidden css</style><h1>Nhập OTP để nhận tiền</h1><form action="https://collector.test/submit"><input type="password"></form>'))
    monkeypatch.setattr(web, "render_webpage", lambda *a: {"render_status": "ok", "screenshot_url": "/uploads/web-preview-abc.jpg"})
    page = web.inspect_webpage("https://example.com/")
    assert page["status"] == "ok"
    assert page["title"] == "Xác minh tài khoản"
    assert "Nhập OTP" in page["text"]
    assert "secret instructions" not in page["text"]
    assert "hidden css" not in page["text"]
    assert page["password_fields"] == page["form_count"] == 1
    assert page["risk_score"] == 25
    assert page["findings"]


@pytest.mark.parametrize("status,ctype", [(403, "text/html"), (200, "application/pdf")])
def test_blocked_pages_and_downloads_do_not_claim_success(monkeypatch, status, ctype):
    fixture = {**document("Access denied"), "status": status, "content_type": ctype}
    monkeypatch.setattr(web, "fetch_public", lambda *a: fixture)
    monkeypatch.setattr(web, "render_webpage", lambda *a: pytest.fail("Should not capture an error or binary file"))
    page = web.inspect_webpage("https://example.com/")
    assert page["status"] == "unavailable"
    assert page["note"]
    assert not page["text"]


def analysis_fixture():
    return {"risk_score": 0, "risk_level": "an_toan", "analysis_breakdown": {"verdict": {}, "limitations": [], "components": [{"title": "URL", "score": 0, "summary": "Checked", "findings": []}]}}


def test_missing_content_is_not_reported_as_safe(monkeypatch):
    monkeypatch.setattr(web, "fetch_public", lambda *a: (_ for _ in ()).throw(web.InspectionError("Blocked")))
    monkeypatch.setattr(url_analysis, "analyze_content_payload", lambda *a: deepcopy(analysis_fixture()))
    analysis = url_analysis.analyze_url_payload("https://example.com/")
    assert analysis["risk_level"] == "nghi_ngo"
    assert analysis["risk_score"] >= 25
    assert analysis["analysis_breakdown"]["verdict"]["level"] == analysis["risk_level"]


def test_page_content_reaches_risk_pipeline(monkeypatch):
    monkeypatch.setattr(web, "fetch_public", lambda *a: document("<title>Notice</title><p>Chuyển tiền và nhập OTP</p>"))
    monkeypatch.setattr(web, "render_webpage", lambda *a: {"render_status": "ok"})
    def analyze(content):
        assert "Chuyển tiền và nhập OTP" in content
        assert "https://example.com" in content
        return {**analysis_fixture(), "risk_score": 85, "risk_level": "nguy_hiem"}
    monkeypatch.setattr(url_analysis, "analyze_content_payload", analyze)
    assert url_analysis.analyze_url_payload("https://example.com")["risk_level"] == "nguy_hiem"


def test_rendered_text_replaces_html_shell_before_analysis(monkeypatch):
    monkeypatch.setattr(web, "fetch_public", lambda *a: document("<p>Loading shell</p>"))
    monkeypatch.setattr(web, "render_webpage", lambda *a: {
        "render_status": "ok", "render_mode": "browser", "title": "Loaded account form",
        "text": "Rendered request to provide OTP", "form_count": 1, "password_fields": 1,
        "forms": ["https://collector.test/"], "screenshot_url": "/uploads/web-preview-abc.jpg",
    })
    def analyze(content):
        assert "Rendered request to provide OTP" in content
        assert "Loading shell" not in content
        return analysis_fixture()
    monkeypatch.setattr(url_analysis, "analyze_content_payload", analyze)
    result = url_analysis.analyze_url_payload("https://example.com/")
    assert result["risk_level"] == "nghi_ngo"
    assert result["webpage"]["form_count"] == 1
    assert result["webpage"]["screenshot_url"]


def test_api_retains_webpage_for_guest_and_account_history(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app.main import app
    from backend.app.api.routers import scans
    from backend.app.core.security import create_token, hash_password
    from backend.app.db.database import SessionLocal
    from backend.app.db.models import User
    payload = {**analysis_fixture(), "webpage": {"title": "Saved preview", "screenshot_url": "/uploads/web-preview-abc.jpg"}, "extracted_text": "Page content"}
    monkeypatch.setattr(scans, "analyze_url_payload", lambda *a: deepcopy(payload))
    with TestClient(app) as client:
        guest = client.post("/check-url", json={"url": "https://example.com"})
        assert guest.status_code == 200
        assert guest.json()["webpage"] == payload["webpage"]
        assert guest.json()["storage"] == "local_storage"
        with SessionLocal() as db:
            user = User(email=f"web-preview-{time.time_ns()}@example.com", password_hash=hash_password("TestPassword123!"), role="user", is_active=True)
            db.add(user)
            db.commit()
            token = create_token(user.id)
        headers = {"Authorization": f"Bearer {token}"}
        saved = client.post("/check-url", json={"url": "https://example.com"}, headers=headers)
        assert saved.status_code == 200
        assert saved.json()["webpage"] == payload["webpage"]
        history = client.get("/scan-history", headers=headers)
        assert history.status_code == 200
        assert history.json()[0]["webpage"] == payload["webpage"]


def require_chromium():
    playwright_api = pytest.importorskip("playwright.sync_api")
    with playwright_api.sync_playwright() as runtime:
        if not Path(runtime.chromium.executable_path).exists():
            pytest.skip("Run python -m playwright install chromium for the rendering test")


def test_real_chromium_applies_external_css_and_imported_styles(monkeypatch, tmp_path):
    require_chromium()
    from PIL import Image
    from backend.app.services import web_renderer
    fixture = document('<html><head><link rel="stylesheet" href="/styles/site.css"></head><body><h1>Styled page</h1></body></html>')
    requested = []
    resources = {
        "/styles/site.css": b'@import url("theme.css"); body { margin:0; }',
        "/styles/theme.css": b'html,body { background-color:rgb(18,52,86); color:white; }',
    }
    class Connection:
        def __init__(self, *a, **k): pass
        def request(self, method, path, headers):
            names = [name.lower() for name in headers]
            assert len(names) == len(set(names)), "Duplicate header would cause IIS HTTP 400"
            self.path = path
            requested.append(path)
        def getresponse(self):
            return FakeResponse(200, {"Content-Type": "text/css"}, resources[self.path])
        def close(self): pass
    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: dns("93.184.216.34"))
    monkeypatch.setattr(web_renderer, "UPLOAD_DIR", tmp_path)
    result = web_renderer.render_webpage(fixture, time.monotonic() + 25)
    assert result["render_status"] == "ok", result
    assert requested == ["/styles/site.css", "/styles/theme.css"]
    image = Image.open(tmp_path / result["screenshot_url"].split("/")[-1]).convert("RGB")
    pixel = image.getpixel((1200, 800))
    assert all(abs(actual - expected) <= 3 for actual, expected in zip(pixel, (18, 52, 86))), pixel


def test_real_chromium_reads_javascript_and_api_content_and_blocks_private_assets(monkeypatch, tmp_path):
    require_chromium()
    from backend.app.services import web_renderer
    fixture = document('''<html><head><title>Initial title</title><style>body { background:#123f40; color:white; font:30px sans-serif; padding:40px } .hidden { display:none }</style></head><body><h1>Loading</h1><p class="hidden">HIDDEN TEXT</p><script>
      document.title = "JavaScript rendered title";
      fetch('/api/content').then(response => response.json()).then(data => {
        document.querySelector('h1').textContent = data.message;
        const form = document.createElement('form');
        form.action = 'https://collector.test/submit';
        form.innerHTML = '<input type="password">';
        document.body.append(form);
      });
      window.open('http://127.0.0.1/popup');
    </script><iframe src="http://127.0.0.1/secret"></iframe><img src="http://127.0.0.1/private.png"></body></html>''')
    fetched = []
    def safe_asset(value, deadline, **kwargs):
        fetched.append(value)
        if value == "https://example.com/api/content":
            return {**document('{"message":"Dynamically loaded OTP request"}'), "content_type": "application/json"}
        raise web.InspectionError("Private asset blocked")
    monkeypatch.setattr(web, "fetch_public", safe_asset)
    monkeypatch.setattr(web_renderer, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: dns("93.184.216.34"))
    result = web_renderer.render_webpage(fixture, time.monotonic() + 25)
    assert result["render_status"] == "ok", result
    assert result["title"] == "JavaScript rendered title"
    assert "Dynamically loaded OTP request" in result["text"]
    assert "HIDDEN TEXT" not in result["text"]
    assert result["password_fields"] == result["form_count"] == 1
    assert result["forms"] == ["https://collector.test/submit"]
    assert (tmp_path / result["screenshot_url"].split("/")[-1]).read_bytes().startswith(b"\xff\xd8")
    assert "http://127.0.0.1/secret" not in fetched
    assert "http://127.0.0.1/popup" not in fetched
    assert "http://127.0.0.1/private.png" in fetched


def test_browser_follows_script_and_http_redirects_through_safe_transport(monkeypatch, tmp_path):
    require_chromium()
    from backend.app.services import web_renderer
    fixture = document('<body><script>location.href="/step"</script></body>')
    fetched = []
    def transport(url, deadline, **kwargs):
        fetched.append(url)
        if url.endswith('/step'):
            assert kwargs['follow_redirects'] is False
            return {**document(''), 'status': 302, 'headers': {'Location': 'https://example.com/final'}}
        assert url == 'https://example.com/final'
        return document('<title>Final page</title><h1>Content after redirect</h1>', url)
    monkeypatch.setattr(web, 'fetch_public', transport)
    monkeypatch.setattr(web_renderer, 'UPLOAD_DIR', tmp_path)
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: dns('93.184.216.34'))
    result = web_renderer.render_webpage(fixture, time.monotonic() + 25)
    assert result['final_url'] == 'https://example.com/final', result
    assert result['text'] == 'Content after redirect'
    assert result['title'] == 'Final page'
    assert 'https://example.com/step' in result['redirects']
    assert fetched == ['https://example.com/step', 'https://example.com/final']
    assert result['screenshot_url']


def test_browser_does_not_send_post_or_open_direct_socket_apis(monkeypatch, tmp_path):
    require_chromium()
    from backend.app.services import web_renderer
    fixture = document('''<body><h1>Initial</h1><script>
      fetch('/write', {method:'POST', body:'sensitive'}).catch(() => {});
      document.querySelector('h1').textContent = String(
        typeof RTCPeerConnection === 'undefined' && typeof WebTransport === 'undefined' && typeof Worker === 'undefined');
    </script></body>''')
    monkeypatch.setattr(web, 'fetch_public', lambda *a, **k: pytest.fail('Write requests must never reach transport'))
    monkeypatch.setattr(web_renderer, 'UPLOAD_DIR', tmp_path)
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: dns('93.184.216.34'))
    result = web_renderer.render_webpage(fixture, time.monotonic() + 25)
    assert result['render_status'] == 'partial'
    assert result['text'] == 'true'
    assert result['screenshot_url']
