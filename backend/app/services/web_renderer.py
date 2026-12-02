"""Render untrusted public pages and collect the DOM behind the screenshot."""
from __future__ import annotations

import asyncio
import base64
import http.client
import html
import logging
import re
import time
import uuid

from backend.app.core.config import UPLOAD_DIR

logger = logging.getLogger(__name__)
MAX_REQUESTS = 120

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
    body_hidden: body && (getComputedStyle(body).opacity === '0' || getComputedStyle(body).visibility === 'hidden'),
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
    return asyncio.run(_render_webpage(document, deadline))


async def _render_webpage(document: dict, deadline: float) -> dict:
    # Import lazily so URL/text scanning still works without browser binaries.
    from backend.app.services.web_inspection import fetch_public, public_target

    result = {"render_mode": "browser", "render_status": "unavailable", "screenshot_url": "",
              "screenshot_note": "", "limitation": ""}
    try:
        from playwright.async_api import async_playwright, TimeoutError as BrowserTimeout, Error as BrowserError
    except ImportError:
        result["screenshot_note"] = "Máy chủ chưa cài Playwright để mở trang và chụp ảnh."
        return result
    try:
        async with async_playwright() as runtime:
            browser = await runtime.chromium.launch(headless=True, args=[
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                "--disable-quic",
                "--disable-gpu",
                "--disable-dev-shm-usage",
            ])
            try:
                context = await browser.new_context(java_script_enabled=True, service_workers="block",
                                              accept_downloads=False, viewport={"width": 1280, "height": 900})
                context.set_default_timeout(4000)
                # These APIs can open sockets outside the HTTP routing boundary.
                # Non-configurable properties prevent site scripts re-enabling them.
                await context.add_init_script("""for (const key of ['RTCPeerConnection', 'webkitRTCPeerConnection', 'WebTransport', 'Worker', 'SharedWorker']) {
                  Object.defineProperty(globalThis, key, {value: undefined, configurable: false, writable: false});
                }""")
                async def close_socket(connection):
                    await connection.close()
                await context.route_web_socket("**/*", close_socket)
                state = {"requests": 0, "bytes": 0, "navigations": 0, "limited": False,
                         "navigation_failed": False, "failed_content": 0,
                         "redirects": list(document["redirects"]), "http_status": document["status"], "last_navigation": document["url"]}
                page = await context.new_page()
                async def dismiss_dialog(dialog):
                    await dialog.dismiss()
                async def close_popup(popup):
                    await popup.close()
                async def cancel_download(download):
                    await download.cancel()
                page.on("dialog", dismiss_dialog)
                page.on("popup", close_popup)
                page.on("download", cancel_download)
                def record_failed_navigation(request):
                    if request.is_navigation_request():
                        logger.debug("Website navigation failed: %s %s (%s, requests=%s, bytes=%s)", request.method,
                                     request.url.split("?", 1)[0], request.failure, state["requests"], state["bytes"])
                page.on("requestfailed", record_failed_navigation)

                failed_resources = {}
                network_slots = asyncio.Semaphore(4)

                async def route_request(route):
                    request = route.request
                    navigation = request.is_navigation_request()
                    try:
                        try:
                            frame = request.frame
                        except BrowserError:
                            # Popup navigation can arrive before its frame exists.
                            await route.abort()
                            return
                        if frame.page != page or frame.parent_frame is not None:
                            await route.abort()
                            return
                        if time.monotonic() >= deadline or state["requests"] >= MAX_REQUESTS or state["bytes"] >= 24 * 1024 * 1024:
                            state["limited"] = True
                            if navigation:
                                state["navigation_failed"] = True
                            await route.abort()
                            return
                        if request.method == "OPTIONS":
                            await route.fulfill(status=204, headers={
                                "Access-Control-Allow-Origin": request.headers.get("origin", "*"),
                                "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
                                "Access-Control-Allow-Headers": request.headers.get("access-control-request-headers", "*"),
                            })
                            return
                        if request.method not in {"GET", "HEAD"} or request.resource_type in {"media", "eventsource", "websocket", "manifest", "other"}:
                            if request.resource_type in {"xhr", "fetch"}:
                                state["failed_content"] += 1
                                failed_resources[request.resource_type] = failed_resources.get(request.resource_type, 0) + 1
                            await route.abort()
                            return
                        state["requests"] += 1
                        if navigation:
                            state["navigations"] += 1
                            if request.url != state["last_navigation"]:
                                state["redirects"].append(state["last_navigation"])
                                state["last_navigation"] = request.url
                            if state["navigations"] > 6:
                                state["navigation_failed"] = True
                                await route.abort()
                                return
                        if navigation and state["navigations"] == 1:
                            resource = document
                        else:
                            # Sync HTTP in the old callback serialized all CSS,
                            # scripts and fonts. Bounded concurrent reads let
                            # modern pages hydrate within the same deadline.
                            headers = await request.all_headers()
                            async with network_slots:
                                resource = await asyncio.to_thread(
                                    fetch_public, request.url, deadline, follow_redirects=not navigation,
                                    headers=headers, browser_cookies=True,
                                )
                        state["bytes"] += len(resource["body"])
                        if not navigation and resource["status"] >= 400 and request.resource_type in {"script", "xhr", "fetch", "stylesheet"}:
                            state["failed_content"] += 1
                            failed_resources[request.resource_type] = failed_resources.get(request.resource_type, 0) + 1
                        if state["bytes"] > 24 * 1024 * 1024:
                            state["limited"] = True
                            await route.abort()
                            return
                        if navigation:
                            if resource["status"] in {301, 302, 303, 307, 308}:
                                state["redirects"].append(request.url)
                                # A new document navigation is always intercepted and
                                # revalidated. Never let Chromium follow a network 3xx
                                # directly outside our DNS-pinned HTTP transport.
                                target = html.escape(resource["headers"]["Location"], quote=True)
                                await route.fulfill(status=200, content_type="text/html", body=f'<meta http-equiv="refresh" content="0;url={target}">')
                                return
                            else:
                                state["http_status"] = resource["status"]
                                if resource["status"] >= 400:
                                    state["navigation_failed"] = True
                                if not any(kind in resource["content_type"].lower() for kind in ("text/html", "application/xhtml+xml")):
                                    state["navigation_failed"] = True
                                    await route.abort()
                                    return
                        headers = {**resource.get("headers", {}), "Content-Type": resource["content_type"]}
                        if navigation:
                            headers["Content-Security-Policy"] = (
                                "default-src http: https: data: blob:; script-src http: https: blob: 'unsafe-inline' 'unsafe-eval'; "
                                "style-src http: https: 'unsafe-inline'; connect-src http: https:; "
                                "worker-src 'none'; frame-src 'none'; object-src 'none'; form-action 'none'"
                            )
                        await route.fulfill(status=resource["status"], body=resource["body"], headers=headers)
                    except BrowserError:
                        # Page/context may already be closing after navigation timeout.
                        return
                    except (OSError, ValueError, http.client.HTTPException):
                        if navigation:
                            state["navigation_failed"] = True
                        elif request.resource_type in {"script", "xhr", "fetch", "stylesheet"}:
                            state["failed_content"] += 1
                            failed_resources[request.resource_type] = failed_resources.get(request.resource_type, 0) + 1
                        try:
                            await route.abort()
                        except BrowserError:
                            pass

                await context.route("**/*", route_request)
                try:
                    await page.goto(document.get("browser_url", document["url"]), wait_until="domcontentloaded", timeout=min(25000, max(100, (deadline - time.monotonic() - 5) * 1000)))
                    await page.wait_for_load_state("networkidle", timeout=min(6000, max(100, (deadline - time.monotonic()) * 1000)))
                except BrowserTimeout:
                    state["limited"] = True
                except Exception:
                    state["navigation_failed"] = True
                # A script may reload after setting anonymous cookies. Wait for
                # that document even when goto was interrupted by navigation.
                try:
                    await page.wait_for_load_state("domcontentloaded", timeout=min(4000, max(100, (deadline - time.monotonic() - 2) * 1000)))
                except BrowserTimeout:
                    state["limited"] = True
                # Reject non-HTTP script navigations such as data: and about:blank.
                if not page.url.startswith(("http://", "https://")):
                    result.update(render_status="partial", access_status="navigation_blocked",
                                  resource_failures=failed_resources,
                                  screenshot_note="Trình duyệt không giữ được giao diện đích sau khi điều hướng hoặc đạt giới hạn tải. Chỉ phân tích được phần HTML ban đầu.",
                                  limitation="Giao diện đích chưa tải hoàn chỉnh; không dùng màn hình lỗi trình duyệt làm ảnh xem trước website.")
                    return result
                final_url, *_ = await asyncio.to_thread(public_target, page.url)
                if "#" in page.url:
                    final_url += "#" + page.url.split("#", 1)[1]
                # Trigger bounded lazy-loaded images/content before capturing.
                # Never click, submit forms or interact with CAPTCHA/login.
                for offset in (600, 1400, 2200):
                    if deadline - time.monotonic() < 3:
                        break
                    try:
                        await page.evaluate("y => window.scrollTo(0, y)", offset)
                        await page.wait_for_timeout(150)
                    except BrowserError:
                        break  # A changing document must not discard the scan.
                for attempt in range(3):
                    try:
                        await page.wait_for_load_state("domcontentloaded", timeout=min(3000, max(100, (deadline - time.monotonic()) * 1000)))
                        await page.evaluate("window.scrollTo(0, 0)")
                        if deadline - time.monotonic() > 2:
                            await page.evaluate("() => Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 500))])")
                        snapshot = await page.evaluate(SNAPSHOT_SCRIPT)
                        final_url, *_ = await asyncio.to_thread(public_target, page.url)
                        if "#" in page.url:
                            final_url += "#" + page.url.split("#", 1)[1]
                        break
                    except BrowserError:
                        if attempt == 2 or deadline - time.monotonic() < 1:
                            raise
                        await page.wait_for_timeout(150)
                height = snapshot.pop("height")
                hidden_body = snapshot.pop("body_hidden", False)
                if hidden_body and snapshot["text"].strip():
                    # Some server-rendered sites hide their entire body until
                    # hydration/API calls finish. Provide an explicitly marked
                    # HTML preview instead of a misleading blank screenshot.
                    await page.add_style_tag(content="body { opacity: 1 !important; visibility: visible !important; }")
                    state["limited"] = True
                    result["preview_mode"] = "html_fallback"
                result.update(snapshot, final_url=final_url, http_status=state["http_status"],
                              redirects=list(dict.fromkeys(state["redirects"])))
                partial = state["limited"] or state["navigation_failed"] or state["failed_content"] > 0
                challenge = len(snapshot["text"]) < 2000 and re.search(
                    r"verify (?:that )?you are human|checking your browser|just a moment|access denied|xác minh bạn là con người|enable javascript and cookies",
                    snapshot["text"], re.I,
                )
                result["render_status"] = "partial" if partial or challenge else "ok"
                result["access_status"] = "challenge" if challenge else "partial" if partial else "readable"
                result["resource_failures"] = failed_resources
                if challenge:
                    result["limitation"] = "Trang đang yêu cầu xác minh/CAPTCHA hoặc chặn truy cập; ảnh có thể chỉ là màn hình xác minh."
                elif partial:
                    result["limitation"] = "Một phần tài nguyên chưa tải được hoặc đã đạt giới hạn chờ; nội dung phân tích có thể chưa đầy đủ."
                if hidden_body:
                    result["limitation"] += " Giao diện chưa khởi tạo xong; ảnh dự phòng chỉ hiển thị nội dung HTML có sẵn sau khi bỏ ẩn lớp body, chưa xác minh thành phần tương tác."
                await page.set_viewport_size({"width": 1280, "height": height})
                name = f"web-preview-{uuid.uuid4().hex}.jpg"
                try:
                    await page.screenshot(path=str(UPLOAD_DIR / name), type="jpeg", quality=80, animations="disabled", timeout=5000)
                    result["screenshot_url"] = f"/uploads/{name}"
                    result["screenshot_note"] = "Ảnh chụp phần đầu website sau khi chạy JavaScript, tối đa 2400 px chiều cao; không phải toàn bộ trang. Không đăng nhập hoặc gửi biểu mẫu."
                except BrowserError:
                    # Capture the current compositor frame if Playwright waits
                    # on fonts/animations that never finish on a partial page.
                    # This does not fetch anything outside the routed transport.
                    try:
                        session = await context.new_cdp_session(page)
                        captured = await asyncio.wait_for(session.send("Page.captureScreenshot", {
                            "format": "jpeg", "quality": 80, "captureBeyondViewport": False,
                        }), timeout=2)
                        (UPLOAD_DIR / name).write_bytes(base64.b64decode(captured["data"]))
                        result["screenshot_url"] = f"/uploads/{name}"
                        result["screenshot_note"] = "Ảnh trạng thái trang tại thời điểm kiểm tra; một số font hoặc tài nguyên có thể chưa tải xong."
                        await session.detach()
                    except (BrowserError, TimeoutError, OSError):
                        result["screenshot_note"] = "Đã đọc nội dung trang nhưng chưa chụp được ảnh giao diện."
                if result.get("preview_mode") == "html_fallback":
                    result["screenshot_note"] = "Bản xem trước HTML dự phòng: đã bỏ ẩn lớp body do giao diện chưa khởi tạo xong; không phải ảnh xác nhận toàn bộ website/game đã chạy."
            finally:
                await browser.close()
    except Exception:
        logger.warning("Không render được website trong trình duyệt cách ly", exc_info=True)
        result["screenshot_note"] = "Chưa chụp được trang thực tế. Máy chủ có thể thiếu Chromium, trang lỗi hoặc chặn truy cập."
        if result.get("text"):
            result["render_status"] = "partial"
    return result
