"""Read public web pages through a DNS-pinned, bounded HTTP transport.

Submitted pages are untrusted data. All browser HTTP requests use the same
transport; frames, downloads, writes and direct socket APIs are blocked.
"""
from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
import time
import zlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from threading import BoundedSemaphore
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

from backend.app.services.web_renderer import render_webpage

MAX_BODY = 2 * 1024 * 1024
_slots = BoundedSemaphore(2)


class InspectionError(ValueError):
    pass


def public_target(value: str) -> tuple[str, str, int, str]:
    """Validate all DNS answers, then pin the actual socket to one public IP."""
    if re.search(r"[\x00-\x20\x7f\\]", value):
        raise InspectionError("URL chứa ký tự không hợp lệ.")
    try:
        parsed = urlsplit(value if "://" in value else f"https://{value}")
        host = (parsed.hostname or "").encode("idna").decode("ascii")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if parsed.scheme not in {"http", "https"} or not host or parsed.username is not None or parsed.password is not None:
            raise ValueError()
        if port not in {80, 443}:
            raise ValueError()
    except (ValueError, UnicodeError) as error:
        raise InspectionError("Chỉ hỗ trợ URL HTTP/HTTPS công khai, cổng 80 hoặc 443 và không chứa thông tin đăng nhập.") from error
    try:
        answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise InspectionError("Không phân giải được tên miền của trang.") from error
    addresses = list(dict.fromkeys(answer[4][0] for answer in answers))
    if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
        raise InspectionError("Không truy cập địa chỉ nội bộ, cục bộ hoặc địa chỉ dành riêng.")
    authority = f"[{host}]" if ":" in host else host
    if port != (443 if parsed.scheme == "https" else 80):
        authority += f":{port}"
    normalized = urlunsplit((parsed.scheme, authority, quote(parsed.path or "/", safe="/%:@!$&'()*+,;=-._~"),
                            quote(parsed.query, safe="/%?:@!$&'()*+,;=-._~"), ""))
    return normalized, host, port, addresses[0]


def fetch_public(value: str, deadline: float, *, follow_redirects: bool = True, headers: dict | None = None,
                 browser_cookies: bool = False) -> dict:
    redirects = []
    cookie_origin = None
    for _ in range(6):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise InspectionError("Trang tải quá thời gian cho phép.")
        url, host, port, address = public_target(value)
        parsed = urlsplit(url)
        if cookie_origin is None:
            cookie_origin = (parsed.scheme, host, port)
        timeout = max(0.1, min(5, deadline - time.monotonic()))
        connection = (http.client.HTTPSConnection(host, port, timeout=timeout, context=ssl.create_default_context())
                      if parsed.scheme == "https" else http.client.HTTPConnection(host, port, timeout=timeout))
        # Keep Host and TLS certificate verification bound to the original host,
        # while bypassing a second DNS lookup (DNS rebinding).
        connection._create_connection = lambda *args, **kwargs: socket.create_connection((address, port), timeout=timeout)
        try:
            request_headers = {
                "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "accept-encoding": "gzip, deflate",
                "accept": "text/html,application/xhtml+xml,text/css,image/*;q=0.8,*/*;q=0.1",
                "accept-language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
            }
            # HTTP header names are case-insensitive. Playwright supplies lower
            # case names; merging them with title-case defaults would send two
            # User-Agent headers, which IIS rejects with HTTP 400 for assets.
            allowed_headers = {"accept", "accept-language", "origin", "referer", "user-agent"}
            # Only the isolated, newly-created Chromium context may forward
            # its own anonymous cookies (including document.cookie). Never
            # forward cookies supplied to our API or from the user's browser.
            if browser_cookies and cookie_origin == (parsed.scheme, host, port):
                allowed_headers.add("cookie")
            request_headers.update({key.lower(): value for key, value in (headers or {}).items()
                                    if key.lower() in allowed_headers})
            connection.request("GET", urlunsplit(("", "", parsed.path, parsed.query, "")), headers=request_headers)
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location:
                    raise InspectionError("Trang chuyển hướng nhưng không cung cấp địa chỉ đích.")
                if not follow_redirects:
                    target, *_ = public_target(urljoin(url, location))
                    return {"url": url, "status": response.status, "body": b"", "content_type": "text/html",
                            "redirects": [], "headers": {"Location": target}}
                redirects.append(url)
                value = urljoin(url, location)
                continue
            encoding = response.getheader("Content-Encoding", "identity").lower()
            if encoding not in {"", "identity", "gzip", "deflate"}:
                raise InspectionError("Trang trả về dữ liệu nén không được hỗ trợ trong chế độ kiểm tra giới hạn.")
            body = bytearray()
            while True:
                if time.monotonic() >= deadline:
                    raise InspectionError("Trang tải quá thời gian cho phép.")
                chunk = response.read(min(65536, MAX_BODY + 1 - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > MAX_BODY:
                    raise InspectionError("Nội dung trang vượt quá giới hạn 2 MB.")
            if encoding in {"gzip", "deflate"}:
                try:
                    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS if encoding == "gzip" else zlib.MAX_WBITS)
                    body = decoder.decompress(bytes(body), MAX_BODY + 1)
                    if len(body) > MAX_BODY or not decoder.eof:
                        raise InspectionError("Nội dung giải nén vượt giới hạn hoặc không đầy đủ.")
                except zlib.error as error:
                    raise InspectionError("Không giải nén được nội dung trang.") from error
            safe_headers = {key: value for key, value in response.getheaders()
                            if key.lower() in {"access-control-allow-origin", "access-control-allow-credentials", "access-control-expose-headers"}}
            return {"url": url, "status": response.status, "body": bytes(body), "headers": safe_headers,
                    "content_type": response.getheader("Content-Type", ""), "redirects": redirects}
        finally:
            connection.close()
    raise InspectionError("Trang chuyển hướng quá nhiều lần.")


class PageContent(HTMLParser):
    SENSITIVE_ATTR_RE = re.compile(
        r"\b(?:otp|one-time-code|passcode|pin|cvv|cvc|card.?number|so.?the|cccd|cmnd|ma.?xac.?thuc)\b",
        re.IGNORECASE,
    )

    def __init__(self, url: str):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.hidden = []
        self.in_title = False
        self.title = []
        self.text = []
        self.description = ""
        self.password_fields = 0
        self.sensitive_fields = 0
        self.forms = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag in {"script", "style", "noscript", "template", "svg"}:
            self.hidden.append(tag)
        if tag == "meta" and attrs.get("name", "").lower() in {"description", "og:description"} and not self.description:
            self.description = (attrs.get("content") or "")[:1000]
        if tag == "input":
            input_type = attrs.get("type", "").lower()
            if input_type == "password":
                self.password_fields += 1
            elif input_type not in {"hidden", "submit", "button"}:
                combined_meta = " ".join(
                    str(attrs.get(k) or "") for k in ("name", "id", "placeholder", "autocomplete", "aria-label")
                )
                if self.SENSITIVE_ATTR_RE.search(combined_meta):
                    self.sensitive_fields += 1
        if tag == "form":
            self.forms.append(urljoin(self.url, attrs.get("action") or self.url))

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.hidden and data.strip():
            self.text.append(data.strip())



def inspect_webpage(value: str) -> dict:
    from backend.app.ai.domain_intelligence import inspect_url

    result = {"status": "unavailable", "requested_url": value, "final_url": "", "title": "",
              "text": "", "description": "", "redirects": [], "findings": [], "risk_score": 0,
              "screenshot_url": "", "screenshot_note": "", "checked_at": datetime.now(timezone.utc).isoformat(),
              "note": "", "http_status": None, "password_fields": 0, "sensitive_fields": 0, "form_count": 0, "render_mode": "html", "render_status": "unavailable", "summary": "",
              "content_type": "", "content_kind": "unknown", "access_status": "unavailable"}
    if not _slots.acquire(blocking=False):
        result["note"] = "Máy chủ đang xử lý các trang khác. Vui lòng thử lại sau."
        return result
    try:
        deadline = time.monotonic() + 40
        document = fetch_public(value, deadline)
        result.update(final_url=document["url"], redirects=document["redirects"], http_status=document["status"],
                      content_type=document["content_type"])
        if not any(kind in document["content_type"].lower() for kind in ("text/html", "application/xhtml+xml")):
            content_type = document["content_type"].lower().split(";")[0].strip()
            result["content_kind"] = ("pdf" if content_type == "application/pdf" else "image" if content_type.startswith("image/")
                                      else "api" if content_type in {"application/json", "application/xml", "text/xml"}
                                      else "text" if content_type.startswith("text/") else "file")
            result.update(access_status="non_html", render_status="not_applicable")
            raise InspectionError(f"Đích là {content_type or 'tệp dữ liệu'}, không phải trang HTML nên không có ảnh giao diện website. Chưa phân tích nội dung tệp này.")
        result["content_kind"] = "html"
        # Keep client-side routes (/#/login) in the browser. HTTP transport
        # correctly omits fragments, but the application router needs them.
        fragment = urlsplit(value).fragment
        if fragment:
            document = {**document, "browser_url": document["url"] + "#" + fragment}
        encoding = re.search(r"charset=[\"']?([\w-]+)", document["content_type"], re.I)
        try:
            html = document["body"].decode(encoding.group(1) if encoding else "utf-8", errors="replace")
        except LookupError:
            html = document["body"].decode("utf-8", errors="replace")
        parser = PageContent(document["url"])
        parser.feed(html)
        result.update(status="ok", title=" ".join(parser.title)[:500], text="\n".join(parser.text)[:18000],
                      description=parser.description, password_fields=parser.password_fields,
                      sensitive_fields=parser.sensitive_fields, form_count=len(parser.forms))
        rendered = render_webpage(document, deadline)
        result.update({key: rendered[key] for key in (
            "title", "text", "description", "password_fields", "sensitive_fields", "form_count", "final_url", "redirects",
            "http_status", "screenshot_url", "screenshot_note", "render_mode", "render_status", "summary", "access_status", "resource_failures", "preview_mode"
        ) if key in rendered})
        if result["render_status"] != "ok":
            result["status"] = "partial"
        result["access_status"] = rendered.get("access_status", "readable" if result["status"] == "ok" else "partial")
        if (result.get("http_status") or 0) >= 400:
            result.update(status="unavailable", access_status="http_error")
            result["note"] = f"Trang trả về HTTP {result['http_status']}; ảnh xem trước (nếu có) là màn hình lỗi/chặn truy cập, chưa phải nội dung đích."
            return result

        initial_domain = inspect_url(value)
        final_domain = inspect_url(result["final_url"]) if result["final_url"] else None
        is_trusted_final = bool(final_domain and final_domain.trusted)

        if (
            initial_domain
            and final_domain
            and initial_domain.registered_domain
            and final_domain.registered_domain
            and initial_domain.registered_domain != final_domain.registered_domain
        ):
            result["findings"].append(
                f"Đường link đã tự động chuyển hướng từ {initial_domain.host} sang tên miền đích {final_domain.host}."
            )
            if not is_trusted_final:
                result["risk_score"] = max(result["risk_score"], 25)

        forms = rendered.get("forms", parser.forms)
        if result["password_fields"]:
            if is_trusted_final:
                result["findings"].append(
                    f"Trang có khung đăng nhập mật khẩu trên tên miền chính thức ({final_domain.registered_domain})."
                )
            else:
                result["findings"].append(
                    "Trang yêu cầu nhập mật khẩu. Tuyệt đối không đăng nhập nếu đây không phải tên miền chính thức bạn tự gõ."
                )
        if result["sensitive_fields"]:
            if is_trusted_final:
                result["findings"].append("Trang có ô nhập mã xác thực/thông tin định danh trên cổng chính thức.")
            else:
                result["risk_score"] = max(result["risk_score"], 55)
                result["findings"].append(
                    "Trang có ô thu thập mã OTP, mã PIN, số thẻ hoặc CCCD trên tên miền chưa xác thực — dấu hiệu rất điển hình của web giả mạo đánh cắp tài khoản."
                )
        external_forms = [
            action for action in forms
            if action and urlsplit(action).hostname and urlsplit(action).hostname != urlsplit(result["final_url"]).hostname
        ]
        if external_forms:
            ext_host = urlsplit(external_forms[0]).hostname or ""
            ext_domain = inspect_url(external_forms[0])
            if not (is_trusted_final and ext_domain and ext_domain.trusted):
                result["risk_score"] = max(result["risk_score"], 25)
                result["findings"].append(
                    f"Biểu mẫu trên trang gửi dữ liệu sang một máy chủ khác ({ext_host}). Cần kiểm tra kỹ trước khi nhập thông tin."
                )
        if (result["password_fields"] or result["sensitive_fields"]) and urlsplit(result["final_url"]).scheme != "https":
            result["risk_score"] = max(result["risk_score"], 65)
            result["findings"].append(
                "Trang đòi nhập mật khẩu/mã xác thực qua kết nối HTTP không mã hóa — kẻ gian có thể đọc trộm ngay lập tức."
            )
        if not result["text"].strip():
            result["note"] = "Trang web trống hoặc chặn trình duyệt đọc chữ (có thể ẩn nội dung sau CAPTCHA/đăng nhập)."
        else:
            result["note"] = (
                "Đã mở trang web trong môi trường cách ly an toàn, tải giao diện thực tế và kiểm tra nội dung hiển thị."
                if result["render_status"] == "ok"
                else "Đã đọc một phần nội dung trang web; một số thành phần phụ bị chặn hoặc tải chậm."
                if rendered.get("text")
                else "Chỉ đọc được mã HTML ban đầu của trang web."
            )
        if rendered.get("limitation"):
            result["note"] += " " + rendered["limitation"]
    except ssl.SSLCertVerificationError:
        result["risk_score"] = max(result["risk_score"], 35)
        result["findings"].append("Chứng chỉ bảo mật HTTPS của trang không hợp lệ hoặc đã hết hạn/giả mạo.")
        result["note"] = "Không xác minh được chứng chỉ bảo mật HTTPS của website nên hệ thống đã chặn truy cập để bảo vệ bạn."
    except (OSError, ValueError, http.client.HTTPException) as error:
        result["note"] = str(error) if isinstance(error, InspectionError) else "Không kết nối được tới website (tên miền không tồn tại, đã bị sập hoặc chặn truy cập)."
    finally:
        _slots.release()
    return result
