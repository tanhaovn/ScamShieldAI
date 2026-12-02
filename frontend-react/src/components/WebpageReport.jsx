import { useState } from "react";
import "./WebpageReport.css";

export default function WebpageReport({ result, apiBase = "", language }) {
  const [failedImage, setFailedImage] = useState("");
  const page = result?.webpage;
  const domainItems = Array.isArray(result?.domain_intelligence) ? result.domain_intelligence : [];
  if (!page && !domainItems.length) return null;

  const en = language === "en";
  const topDomain = domainItems.reduce(
    (best, item) => (!best || (Number(item.score) || 0) > (Number(best.score) || 0) ? item : best),
    null,
  );
  const impersonatedBrand = topDomain?.impersonated_brand || "";
  const officialDomain = topDomain?.official_domain || "";
  const isTrustedDomain = Boolean(topDomain?.trusted) && domainItems.every((item) => item.trusted);

  // If this was a message/image/PDF containing links (without full webpage render),
  // render a compact, easy-to-read Link Safety Summary card!
  if (!page) {
    return (
      <section className="web-report is-compact" aria-label={en ? "Detected link check" : "Kiểm tra đường link phát hiện"}>
        <header className="web-report-heading">
          <div>
            <span>{en ? "LINK CHECK" : "KIỂM TRA ĐƯỜNG LINK"}</span>
            <h3>{en ? "Links found in this content" : "Đường link xuất hiện trong nội dung"}</h3>
          </div>
          {impersonatedBrand ? (
            <span className="web-report-status is-danger">
              {en ? `Fake "${impersonatedBrand}" domain` : `Giả mạo "${impersonatedBrand}"`}
            </span>
          ) : isTrustedDomain ? (
            <span className="web-report-status is-complete">
              {en ? "Official domain" : "Tên miền chính thức"}
            </span>
          ) : (
            <span className="web-report-status is-partial">
              {en ? `${domainItems.length} link(s) checked` : `Đã kiểm tra ${domainItems.length} tên miền`}
            </span>
          )}
        </header>
        <div className="web-domain-list">
          {domainItems.slice(0, 5).map((item, idx) => (
            <article key={`${item.host}-${idx}`} className={`web-domain-card level-${item.level || "low"}`}>
              <div className="web-domain-card-head">
                <strong>{item.host}</strong>
                <span>
                  {item.trusted
                    ? (en ? "Official" : "Chính thức")
                    : item.level === "high"
                      ? (en ? "High risk" : "Rủi ro cao")
                      : item.level === "review"
                        ? (en ? "Suspicious" : "Đáng nghi")
                        : (en ? "Low risk" : "Ít dấu hiệu lạ")}
                </span>
              </div>
              {item.impersonated_brand && item.official_domain && (
                <p className="web-brand-alert">
                  {en
                    ? `Warning: This address mimics "${item.impersonated_brand}". The real official website is ${item.official_domain}.`
                    : `Cảnh báo: Tên miền này đang nhái thương hiệu “${item.impersonated_brand}”. Địa chỉ thật chính thức phải là ${item.official_domain}.`}
                </p>
              )}
              {Array.isArray(item.signals) && item.signals.length > 0 && (
                <ul className="web-report-findings">
                  {item.signals.map((sig, sigIdx) => <li key={sigIdx}>{sig}</li>)}
                </ul>
              )}
            </article>
          ))}
        </div>
      </section>
    );
  }

  // Only display images produced by our scanner, never an arbitrary remote URL.
  const imagePath = /^\/uploads\/web-preview-[a-f0-9]+\.jpg$/.test(page.screenshot_url || "") ? page.screenshot_url : "";
  const image = imagePath ? `${apiBase}${imagePath}` : "";
  const complete = page.status === "ok" && Boolean(page.text?.trim());
  const reputation = result.google_safe_browsing || {};
  const matched = Boolean(reputation.matches?.length);
  const redirected = Boolean(page.final_url && page.requested_url && page.final_url !== page.requested_url && page.redirects?.length > 0);
  const sensitiveInputs = Number(page.sensitive_fields) || 0;
  const nonHtml = page.access_status === "non_html";
  const accessLabels = en
    ? { challenge: "Verification / CAPTCHA", http_error: "HTTP error / access blocked", non_html: "File or data endpoint", navigation_blocked: "Preview navigation failed", partial: "Partially loaded", readable: "Page read" }
    : { challenge: "Trang xác minh / CAPTCHA", http_error: "Lỗi HTTP / bị chặn truy cập", non_html: "Link tệp hoặc dữ liệu", navigation_blocked: "Chưa tải được giao diện đích", partial: "Chỉ tải được một phần", readable: "Đã đọc trang" };

  return (
    <section className="web-report" aria-label={en ? "Website inspection" : "Phân tích bên trong đường link"}>
      <header className="web-report-heading">
        <div>
          <span>{en ? "INSIDE THE LINK" : "SOI BÊN TRONG ĐƯỜNG LINK"}</span>
          <h3>{en ? "Safe website preview & domain check" : "Kiểm tra tên miền & nội dung trang web"}</h3>
        </div>
        <div className="web-report-badges">
          {impersonatedBrand && (
            <span className="web-report-status is-danger">
              {en ? `Impersonates ${impersonatedBrand}` : `Mạo danh ${impersonatedBrand}`}
            </span>
          )}
          {isTrustedDomain && !matched && (
            <span className="web-report-status is-complete">
              {en ? "Verified official domain" : "Tên miền chính thức"}
            </span>
          )}
          <span className={`web-report-status ${complete ? "is-complete" : "is-partial"}`}>
            {accessLabels[page.access_status] || (complete ? (en ? "Page content inspected" : "Đã đọc nội dung trang") : (en ? "Limited page access" : "Chưa đọc đủ nội dung"))}
          </span>
        </div>
      </header>

      {impersonatedBrand && officialDomain && (
        <div className="web-impersonation-banner" role="alert">
          <strong>{en ? "Brand Impersonation Alert:" : "Cảnh báo giả mạo thương hiệu:"}</strong>{" "}
          {en
            ? `This link uses "${topDomain.host}" to mimic "${impersonatedBrand}". The real official address is ${officialDomain}. Do not enter your password or OTP!`
            : `Đường link đang dùng tên miền lạ “${topDomain.host}” để giả dạng “${impersonatedBrand}”. Trang chính thức thật sự là ${officialDomain}. Tuyệt đối không đăng nhập hay nhập mã OTP!`}
        </div>
      )}

      {redirected && (
        <div className="web-redirect-banner">
          <strong>{en ? "Automatic redirect detected:" : "Đường link tự chuyển hướng:"}</strong>{" "}
          <span>{page.requested_url}</span> <b aria-hidden="true">→</b> <span>{page.final_url}</span>
        </div>
      )}

      <div className="web-report-grid">
        <section className="web-report-preview">
          <h4>{page.preview_mode === "html_fallback" ? (en ? "Fallback HTML preview (incomplete)" : "Bản xem trước HTML dự phòng (chưa đầy đủ)") : en ? "Isolated browser screenshot" : "Ảnh chụp trang web thực tế (mở cách ly)"}</h4>
          <div className="web-report-address">{page.final_url || page.requested_url}</div>
          {image && failedImage !== image ? (
            <a href={image} target="_blank" rel="noopener noreferrer" aria-label={en ? "View full screenshot" : "Bấm để phóng to ảnh chụp trang web"}>
              <img src={image} onError={() => setFailedImage(image)} alt={en ? `Website screenshot: ${page.title || page.final_url}` : `Ảnh chụp website: ${page.title || page.final_url}`} />
            </a>
          ) : (
            <div className="web-report-placeholder">
              <span aria-hidden="true">▧</span>
              <strong>{nonHtml ? (en ? "This link has no HTML website preview" : "Đích này không phải giao diện website HTML") : en ? "Screenshot unavailable" : "Chưa có ảnh chụp giao diện"}</strong>
              <p>{failedImage === image && image ? (en ? "This saved image is no longer available." : "Ảnh chụp cũ không còn lưu trên máy chủ.") : page.screenshot_note || page.note}</p>
            </div>
          )}
          <p className="web-report-caption">{page.screenshot_note || (en ? "Captured safely without logging in or submitting forms." : "Hệ thống tự mở trang trong trình duyệt cách ly để bạn xem trước mà không cần tự bấm vào link.")}</p>
        </section>
        <section className="web-report-content">
          <h4>{en ? "What does this website ask or show?" : "Trang web này đang hiển thị gì?"}</h4>
          <h5>{page.title || (en ? "No page title found" : "Trang không có tiêu đề rõ ràng")}</h5>
          {page.description && <p>{page.description}</p>}
          {page.summary && page.summary !== page.description && <p className="web-report-page-summary">{page.summary}</p>}
          <dl className="web-report-facts">
            <div><dt>{en ? "Destination domain" : "Tên miền đích"}</dt><dd>{topDomain?.host || "—"}</dd></div>
            <div><dt>{en ? "Password / OTP-Card inputs" : "Ô nhập mật khẩu / OTP-Thẻ"}</dt><dd>{page.status !== "unavailable" ? `${page.password_fields || 0} / ${sensitiveInputs}` : "—"}</dd></div>
            <div><dt>{en ? "Forms on page" : "Số biểu mẫu thu thập"}</dt><dd>{page.status !== "unavailable" ? `${page.form_count || 0}` : "—"}</dd></div>
            <div><dt>Google Safe Browsing</dt><dd>{matched ? (en ? "Dangerous match!" : "Khớp danh sách độc hại!") : reputation.available ? (en ? "Not on known blocklist" : "Chưa có trong danh sách chặn") : (en ? "Offline local check" : "Kiểm tra cục bộ")}</dd></div>
            <div><dt>{en ? "HTTP status" : "Phản hồi máy chủ"}</dt><dd>{page.http_status ?? (en ? "Unreachable" : "Không phản hồi")}</dd></div>
          </dl>
          <p className="web-report-note">{page.note}</p>
          {page.assessment && <p className="web-report-note">{en ? "Risk is based on observed evidence. Missing content does not add risk points; an incomplete check cannot establish safety." : page.assessment.score_explanation}</p>}
          {page.resource_failures && Object.keys(page.resource_failures).length > 0 && <p className="web-report-caption">{en ? "Resources that could not be loaded" : "Tài nguyên chưa tải được"}: {Object.entries(page.resource_failures).map(([kind, count]) => `${kind}: ${count}`).join(", ")}. {en ? "The preview may differ from a normal browser." : "Giao diện xem trước có thể khác trình duyệt thông thường."}</p>}
          {(page.findings?.length > 0 || (topDomain?.signals?.length > 0 && !isTrustedDomain)) && (
            <ul className="web-report-findings">
              {(topDomain?.signals || []).filter(() => !isTrustedDomain).map((sig, idx) => <li key={`dom-${idx}`}>{sig}</li>)}
              {(page.findings || []).map((finding, index) => <li key={`pg-${index}`}>{finding}</li>)}
            </ul>
          )}
          <details className="web-report-text">
            <summary>{en ? "Read text extracted from website" : "Xem chữ đọc được bên trong trang web"}</summary>
            <pre>{page.text || (en ? "No page text was retrieved." : "Chưa lấy được văn bản bên trong trang.")}</pre>
          </details>
          {page.redirects?.length > 0 && (
            <details className="web-report-text">
              <summary>{en ? "Redirect chain" : "Chi tiết các bước chuyển hướng"} ({page.redirects.length})</summary>
              <ol>{[...page.redirects, page.final_url].filter(Boolean).map((url, index) => <li key={index}>{url}</li>)}</ol>
            </details>
          )}
          <small className="web-report-caution">{en ? "Newly created scam sites may not appear on blocklists yet. Always check the domain spelling before entering credentials." : "Website lừa đảo mới tạo trong vài giờ có thể chưa kịp bị chặn quốc tế. Luôn nhìn kỹ từng chữ của tên miền trước khi đăng nhập."}</small>
        </section>
      </div>
    </section>
  );
}
