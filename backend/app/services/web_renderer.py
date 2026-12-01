"""Render untrusted public pages and collect the DOM behind the screenshot."""
from __future__ import annotations

import http.client
import html
import re
import time
import uuid

from backend.app.core.config import UPLOAD_DIR

SNAPSHOT_SCRIPT = """() => {
  const body = document.body;
  const main = document.querySelector('main, article, [role="main"]') || body;
  const inputs = Array.from(document.querySelectorAll('input, textarea'));
  const sensitivePattern = /\\b(otp|one-time-code|passcode|pin|cvv|cvc|card.?number|so.?the|cccd|cmnd|ma.?xac.?thuc)\\b/i;
  const sensitiveFields = inputs.filter((el) => {
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (type === 'hidden' || type === 'submit' || type === 'button') return false;
    const meta = [
      el.getAttribute('name'),
      el.getAttribute('id'),
      el.getAttribute('placeholder'),
      el.getAttribute('autocomplete'),
      el.getAttribute('aria-label'),
    ].filter(Boolean).join(' ');
    return sensitivePattern.test(meta);
  }).length;
  return {
    title: document.title.slice(0, 500),
    text: (body?.innerText || '').slice(0, 18000),
    description: (document.querySelector('meta[name="description"]')?.content || '').slice(0, 1000),
    summary: (main?.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 700),
    password_fields: document.querySelectorAll('input[type="password"]').length,
    sensitive_fields: sensitiveFields,
    form_count: document.forms.length,
    forms: Array.from(document.forms).slice(0, 100).map(form => form.action),
    height: Math.min(2400, Math.max(900, body?.scrollHeight || 900))
  };
}"""


def render_webpage(document: dict, deadline: float) -> dict:
    # Import lazily so URL/text scanning still works without browser binaries.
    from backend.app.services.web_inspection import fetch_public, public_target

    result = {"render_mode": "browser", "render_status": "unavailable", "screenshot_url": "",
              "screenshot_note": "", "limitation": ""}
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout, Error as BrowserError
    except ImportError:
        result["screenshot_note"] = "Máy chủ chưa cài Playwright để mở trang và chụp ảnh."
        return result
    try:
        with sync_playwright() as runtime:
            browser = runtime.chromium.launch(headless=True, args=[
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                "--disable-quic",
            ])
            try:
                context = browser.new_context(java_script_enabled=True, service_workers="block",
                                              accept_downloads=False, viewport={"width": 1280, "height": 900})
                context.set_default_timeout(4000)
                # These APIs can open sockets outside the HTTP routing boundary.
                # Non-configurable properties prevent site scripts re-enabling them.
                context.add_init_script("""for (const key of ['RTCPeerConnection', 'webkitRTCPeerConnection', 'WebTransport', 'Worker', 'SharedWorker']) {
                  Object.defineProperty(globalThis, key, {value: undefined, configurable: false, writable: false});
                }""")
                context.route_web_socket("**/*", lambda connection: connection.close())
                state = {"requests": 0, "bytes": 0, "navigations": 0, "limited": False,
                         "navigation_failed": False, "failed_content": 0,
                         "redirects": list(document["redirects"]), "http_status": document["status"], "last_navigation": document["url"]}
                page = context.new_page()
                page.on("dialog", lambda dialog: dialog.dismiss())
                page.on("popup", lambda popup: popup.close())
                page.on("download", lambda download: download.cancel())

                def route_request(route):
                    request = route.request
                    navigation = request.is_navigation_request()
                    try:
                        try:
                            frame = request.frame
                        except BrowserError:
                            # Popup navigation can arrive before its frame exists.
                            route.abort()
                            return
                        if frame.page != page or frame.parent_frame is not None:
                            route.abort()
                            return
                        if time.monotonic() >= deadline or state["requests"] >= 70 or state["bytes"] >= 24 * 1024 * 1024:
                            state["limited"] = True
                            if navigation:
                                state["navigation_failed"] = True
                            route.abort()
                            return
                        if request.method == "OPTIONS":
                            route.fulfill(status=204, headers={
                                "Access-Control-Allow-Origin": request.headers.get("origin", "*"),
                                "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
                                "Access-Control-Allow-Headers": request.headers.get("access-control-request-headers", "*"),
                            })
                            return
                        if request.method not in {"GET", "HEAD"} or request.resource_type in {"media", "eventsource", "websocket", "manifest", "other"}:
                            if request.resource_type in {"xhr", "fetch"}:
                                state["failed_content"] += 1
                            route.abort()
                            return
                        state["requests"] += 1
                        if navigation:
                            state["navigations"] += 1
                            if request.url != state["last_navigation"]:
                                state["redirects"].append(state["last_navigation"])
                                state["last_navigation"] = request.url
                            if state["navigations"] > 6:
                                state["navigation_failed"] = True
                                route.abort()
                                return
                        if navigation and state["navigations"] == 1:
                            resource = document
                        else:
                            resource = fetch_public(request.url, deadline, follow_redirects=not navigation, headers=request.headers)
                        state["bytes"] += len(resource["body"])
                        if not navigation and resource["status"] >= 400 and request.resource_type in {"script", "xhr", "fetch", "stylesheet"}:
                            state["failed_content"] += 1
                        if state["bytes"] > 24 * 1024 * 1024:
                            state["limited"] = True
                            route.abort()
                            return
                        if navigation:
                            if resource["status"] in {301, 302, 303, 307, 308}:
                                state["redirects"].append(request.url)
                                # A new document navigation is always intercepted and
                                # revalidated. Never let Chromium follow a network 3xx
                                # directly outside our DNS-pinned HTTP transport.
                                target = html.escape(resource["headers"]["Location"], quote=True)
                                route.fulfill(status=200, content_type="text/html", body=f'<meta http-equiv="refresh" content="0;url={target}">')
                                return
                            else:
                                state["http_status"] = resource["status"]
                                if resource["status"] >= 400:
                                    state["navigation_failed"] = True
                                if not any(kind in resource["content_type"].lower() for kind in ("text/html", "application/xhtml+xml")):
                                    state["navigation_failed"] = True
                                    route.abort()
                                    return
                        headers = {**resource.get("headers", {}), "Content-Type": resource["content_type"]}
                        if navigation:
                            headers["Content-Security-Policy"] = (
                                "default-src http: https: data: blob:; script-src http: https: blob: 'unsafe-inline' 'unsafe-eval'; "
                                "style-src http: https: 'unsafe-inline'; connect-src http: https:; "
                                "worker-src 'none'; frame-src 'none'; object-src 'none'; form-action 'none'"
                            )
                        route.fulfill(status=resource["status"], body=resource["body"], headers=headers)
                    except (OSError, ValueError, http.client.HTTPException):
                        if navigation:
                            state["navigation_failed"] = True
                        elif request.resource_type in {"script", "xhr", "fetch", "stylesheet"}:
                            state["failed_content"] += 1
                        route.abort()

                context.route("**/*", route_request)
                try:
                    page.goto(document["url"], wait_until="domcontentloaded", timeout=15000)
                    page.wait_for_load_state("networkidle", timeout=min(6000, max(100, (deadline - time.monotonic()) * 1000)))
                except BrowserTimeout:
                    state["limited"] = True
                except Exception:
                    state["navigation_failed"] = True
                # Reject non-HTTP script navigations such as data: and about:blank.
                final_url, *_ = public_target(page.url)
                snapshot = page.evaluate(SNAPSHOT_SCRIPT)
                height = snapshot.pop("height")
                result.update(snapshot, final_url=final_url, http_status=state["http_status"],
                              redirects=list(dict.fromkeys(state["redirects"])))
                partial = state["limited"] or state["navigation_failed"] or state["failed_content"] > 0
                challenge = len(snapshot["text"]) < 2000 and re.search(
                    r"verify (?:that )?you are human|checking your browser|just a moment|access denied|xác minh bạn là con người|enable javascript and cookies",
                    snapshot["text"], re.I,
                )
                result["render_status"] = "partial" if partial or challenge else "ok"
                if challenge:
                    result["limitation"] = "Trang đang yêu cầu xác minh/CAPTCHA hoặc chặn truy cập; ảnh có thể chỉ là màn hình xác minh."
                elif partial:
                    result["limitation"] = "Một phần tài nguyên chưa tải được hoặc đã đạt giới hạn chờ; nội dung phân tích có thể chưa đầy đủ."
                page.set_viewport_size({"width": 1280, "height": height})
                name = f"web-preview-{uuid.uuid4().hex}.jpg"
                page.screenshot(path=str(UPLOAD_DIR / name), type="jpeg", quality=80, animations="disabled", timeout=5000)
                result["screenshot_url"] = f"/uploads/{name}"
                result["screenshot_note"] = "Ảnh chụp website sau khi chạy JavaScript, tối đa 2400 px chiều cao. Không đăng nhập hoặc gửi biểu mẫu."
            finally:
                browser.close()
    except Exception:
        result["screenshot_note"] = "Chưa chụp được trang thực tế. Máy chủ có thể thiếu Chromium, trang lỗi hoặc chặn truy cập."
        if result.get("text"):
            result["render_status"] = "partial"
    return result
