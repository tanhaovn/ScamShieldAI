import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { exportScanReport } from "../../utils/reportExport";
import { isValidUrlOrDomain } from "../../utils/inputValidation";
import { hasInsufficientUrlEvidence } from "../../utils/urlAssessment";
import WebpageReport from "../../components/WebpageReport";
import MediaReport from "../../components/MediaReport";
import ExplanationRating from "../../components/ExplanationRating";
import "./ScanPage.css";
import "./scan-redesign.css";

function ScanViewport({ imageSource, loading, result, mode, textPreview, documentName, language }) {
  const en = language === "en";
  const sourceReady = Boolean(imageSource || textPreview || documentName);
  const status = loading ? (en ? "Analyzing" : "Đang phân tích") : result ? (en ? "Completed" : "Đã hoàn tất") : sourceReady ? (en ? "Ready to check" : "Sẵn sàng kiểm tra") : (en ? "Waiting for content" : "Chờ nội dung");
  const sourceLabels = en ? { image: "Image & QR", media: "Audio & Video", text: "Message", url: "Link", pdf: "PDF document" } : { image: "Ảnh & QR", media: "Âm thanh & Video", text: "Tin nhắn", url: "Đường link", pdf: "Tài liệu PDF" };
  const annotations = result?.image_annotations || [];
  const dimensions = result?.image_dimensions;
  const canAnnotate = Boolean(imageSource && dimensions?.width && dimensions?.height);
  const markerUnit = canAnnotate ? Math.max(dimensions.width, dimensions.height) / 100 : 10;
  return (
    <div className={`scan-viewport ${loading ? "is-scanning" : ""} ${sourceReady ? "has-image" : ""} source-${mode}`}>
      {imageSource ? (
        canAnnotate ? (
          <svg
            className="scan-annotated-image"
            viewBox={`0 0 ${dimensions.width} ${dimensions.height}`}
            preserveAspectRatio="xMidYMid meet"
            role="img"
            aria-label={en ? `Analyzed image with ${annotations.length} areas to review` : `Ảnh đã phân tích, phát hiện ${annotations.length} vùng cần chú ý`}
          >
            <image href={imageSource} width={dimensions.width} height={dimensions.height} />
            {annotations.map((region, index) => {
              const badgeX = Math.max(region.left, markerUnit * 1.35);
              const badgeY = Math.max(region.top, markerUnit * 1.35);
              return (
                <g className={`scan-image-annotation ${region.severity || "warning"}`} key={`${region.label}-${index}`}>
                  <rect x={region.left} y={region.top} width={region.width} height={region.height} rx={markerUnit * 0.45} />
                  <circle cx={badgeX} cy={badgeY} r={markerUnit * 1.15} />
                  <text x={badgeX} y={badgeY} fontSize={markerUnit * 1.25}>{index + 1}</text>
                  <title>{`${region.label}: ${region.reason}`}</title>
                </g>
              );
            })}
          </svg>
        ) : <img src={imageSource} alt={en ? "Image awaiting analysis" : "Ảnh đang chờ phân tích"} />
      ) : sourceReady ? (
        <div className="scan-source-preview">
          <span className="scan-source-symbol">{mode === "pdf" ? "PDF" : mode === "url" ? "URL" : "TXT"}</span>
          <small>{sourceLabels[mode]}</small>
          <strong>{documentName || textPreview}</strong>
          <p>{mode === "pdf" ? (en ? "Up to 10 pages · scanned OCR · automatic QR detection" : "Tối đa 10 trang · OCR bản scan · tự động tìm QR") : (en ? "Content secured and ready for analysis" : "Nội dung đã khóa và sẵn sàng phân tích")}</p>
        </div>
      ) : (
        <div className="scan-idle-core" aria-hidden="true">
          <div className="scan-idle-ring ring-one" />
          <div className="scan-idle-ring ring-two" />
          <div className="scan-idle-ring ring-three" />
          <div className="scan-idle-shield">
            <svg viewBox="0 0 48 48">
              <path d="M24 4 40 10v12c0 10.6-6.5 17.7-16 22-9.5-4.3-16-11.4-16-22V10z" />
              <path d="M16 25h5l3-8 4 14 3-6h4" />
            </svg>
            <strong>{sourceLabels[mode]}</strong>
            <small>{en ? "Waiting for input" : "Đang chờ dữ liệu đầu vào"}</small>
          </div>
        </div>
      )}

      <div className="scan-hud-grid" />
      <div className="scan-beam" />
      <span className="scan-lock lock-tl" />
      <span className="scan-lock lock-tr" />
      <span className="scan-lock lock-bl" />
      <span className="scan-lock lock-br" />
      <div className="scan-axis axis-x" />
      <div className="scan-axis axis-y" />

      <div className="scan-hud-top">
        <span className="scan-status"><i /> {status}</span>
        <span className="scan-resolution">{sourceLabels[mode]}</span>
      </div>
      {loading && (
        <div className="scan-progress-overlay">
          <strong>{en ? "ANALYZING" : "ĐANG PHÂN TÍCH"}</strong>
          <span><i /></span>
          <small>{mode === "url"
            ? (en ? "Reading the website, capturing a preview and checking risk signals..." : "Đang đọc website, chụp ảnh xem trước và kiểm tra dấu hiệu rủi ro...")
            : (en ? "Extracting data and checking scam signals..." : "Trích xuất dữ liệu và đối chiếu tín hiệu lừa đảo...")}</small>
        </div>
      )}
      {!loading && annotations.length > 0 && (
        <div className="scan-annotation-count"><i /> {en ? `${annotations.length} notable areas marked on the image` : `Đã khoanh ${annotations.length} vùng đáng chú ý trên ảnh`}</div>
      )}
    </div>
  );
}

function normalizeForMatch(value) {
  return value
    .toLocaleLowerCase("vi-VN")
    .replace(/đ/g, "d")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

function HighlightedContent({ text, terms = [], urls = [], language }) {
  if (!text) return <span>{language === "en" ? "No text could be recognized in this content." : "Không nhận diện được văn bản trong nội dung này."}</span>;

  const characters = Array.from(text);
  let normalizedText = "";
  const normalizedToOriginal = [];
  characters.forEach((character, originalIndex) => {
    const normalizedCharacter = normalizeForMatch(character);
    Array.from(normalizedCharacter).forEach((part) => {
      normalizedText += part;
      normalizedToOriginal.push(originalIndex);
    });
  });

  const candidates = [...terms, ...urls]
    .map((value) => String(value || "").trim())
    .filter((value) => value.length >= 2)
    .sort((left, right) => right.length - left.length);
  const ranges = [];
  candidates.forEach((candidate) => {
    const needle = normalizeForMatch(candidate);
    let position = normalizedText.indexOf(needle);
    while (needle && position >= 0) {
      const start = normalizedToOriginal[position];
      const end = normalizedToOriginal[position + needle.length - 1] + 1;
      if (!ranges.some((range) => start < range.end && end > range.start)) {
        ranges.push({ start, end });
      }
      position = normalizedText.indexOf(needle, position + needle.length);
    }
  });

  if (!ranges.length) return <span>{text}</span>;
  ranges.sort((left, right) => left.start - right.start);
  const output = [];
  let cursor = 0;
  ranges.forEach((range, index) => {
    if (range.start > cursor) output.push(characters.slice(cursor, range.start).join(""));
    output.push(<mark key={`${range.start}-${index}`}>{characters.slice(range.start, range.end).join("")}</mark>);
    cursor = range.end;
  });
  if (cursor < characters.length) output.push(characters.slice(cursor).join(""));
  return output;
}

function AiExplanationAssistant({ result, apiBase, language, evidence }) {
  const en = language === "en";
  const [open, setOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);

  async function askGemini(value) {
    const nextQuestion = String(value || question).trim();
    if (!nextQuestion || loading) return;
    setMessages((current) => [...current, { role: "user", text: nextQuestion }]);
    setQuestion("");
    setLoading(true);
    try {
      const response = await fetch(`${apiBase}/explain-result`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: nextQuestion,
          language,
          risk_score: Math.min(100, Math.max(0, Number(result.risk_score) || 0)),
          risk_level: result.risk_level || "unknown",
          source_type: result.source_type || "unknown",
          explanation: String(result.explanation || "").slice(0, 8000),
          extracted_text: String(result.extracted_text || "").slice(0, 6000),
          evidence: (evidence || []).slice(0, 8).map((item) => ({
            observation: String(item.observation || "").slice(0, 1000),
            why_risky: String(item.why_risky || "").slice(0, 2000),
          })),
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || (en ? "Gemini is unavailable right now." : "Gemini hiện chưa sẵn sàng."));
      setMessages((current) => [...current, { role: "assistant", text: payload.answer, model: payload.model }]);
    } catch (error) {
      setMessages((current) => [...current, { role: "error", text: error.message }]);
    } finally {
      setLoading(false);
    }
  }

  const quickQuestions = en
    ? [
      "Which exact detail is most suspicious?",
      "How can I verify this safely?",
      "What if I already clicked or replied?",
    ]
    : [
      "Chi tiết nào đáng ngờ nhất?",
      "Làm sao tự kiểm chứng nhanh?",
      "Lỡ bấm link hoặc trả lời rồi thì xử lý sao?",
    ];
  return <>
    <button type="button" className="scan-ai-ask-trigger" onClick={() => setOpen(true)}><span className="scan-ai-trigger-icon">AI</span>{en ? "Ask" : "Hỏi"}</button>
    {open && createPortal(<div className="scan-ai-dialog-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setOpen(false); }}>
      <section className="scan-ai-assistant" role="dialog" aria-modal="false" aria-label={en ? "AI explanation assistant" : "Trợ lý AI giải thích kết quả"}>
        <header>
          <span className="scan-ai-avatar" aria-hidden="true"><i /><b>AI</b></span>
          <div><small>{en ? "AI EXPLANATION ASSISTANT" : "TRỢ LÝ AI GIẢI THÍCH"}</small><strong>{en ? "Short, specific answers about this scan" : "Giải đáp ngắn gọn, đúng trọng tâm mẫu này"}</strong></div>
          <span className="scan-ai-online"><i />{en ? "Ready" : "Sẵn sàng"}</span>
          <button type="button" className="scan-ai-dialog-close" onClick={() => setOpen(false)} aria-label={en ? "Close" : "Đóng"}>×</button>
        </header>
        <div className="scan-ai-chat">
          <div className="scan-ai-message assistant"><span className="scan-ai-avatar mini" aria-hidden="true"><b>AI</b></span><p>{en ? "Ask about any specific phrase, link, QR code, or next step in this result." : "Chọn nhanh câu hỏi dưới đây hoặc nhập chi tiết bạn muốn kiểm tra kỹ hơn:"}</p></div>
          {!messages.length && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
              {quickQuestions.map((q) => (
                <button key={q} type="button" className="scan-ai-quick-question" onClick={() => askGemini(q)}>{q}</button>
              ))}
            </div>
          )}
          {messages.map((message, index) => <div className={`scan-ai-message ${message.role}`} key={`${message.role}-${index}`}><span>{message.role === "user" ? (en ? "You" : "Bạn") : message.role === "error" ? "!" : "AI"}</span><p>{message.text}</p>{message.model && <small>{message.model}</small>}</div>)}
          {loading && <div className="scan-ai-message assistant loading"><span className="scan-ai-avatar mini"><b>AI</b></span><p>{en ? "AI is reviewing the evidence" : "AI đang xem lại các bằng chứng"}<i /><i /><i /></p></div>}
        </div>
        <form onSubmit={(event) => { event.preventDefault(); askGemini(); }}>
          <input value={question} onChange={(event) => setQuestion(event.target.value)} maxLength={600} autoFocus placeholder={en ? "Ask a follow-up question..." : "Hỏi thêm về kết quả này..."} />
          <button type="submit" disabled={!question.trim() || loading}>{en ? "Ask" : "Hỏi"}<span>→</span></button>
        </form>
        <p className="scan-ai-disclaimer">{en ? "The current result and extracted text are sent to the AI only when you ask. AI answers may be inaccurate." : "Kết quả hiện tại và văn bản trích xuất chỉ được gửi tới AI khi bạn đặt câu hỏi. Câu trả lời AI có thể chưa hoàn toàn chính xác."}</p>
      </section>
    </div>, document.body)}
  </>;
}

function ResultFeedback({ result, apiBase, language }) {
  const en = language === "en";
  const [choice, setChoice] = useState("");
  const [note, setNote] = useState("");
  const [status, setStatus] = useState("idle");
  const options = [
    ["correct", en ? "Result is correct" : "Kết quả đúng", en ? "The warning matches this content" : "Cảnh báo phù hợp với nội dung", "✓"],
    ["false_alarm", en ? "False warning" : "Cảnh báo sai", en ? "Safe content was flagged" : "Nội dung an toàn nhưng bị cảnh báo", "!"],
    ["missed_scam", en ? "Missed a scam" : "Bỏ sót lừa đảo", en ? "The result should be more severe" : "Kết quả chưa cảnh báo đúng mức", "+"],
  ];

  async function submitFeedback() {
    if (!choice || status === "sending") return;
    setStatus("sending");
    try {
      const response = await fetch(`${apiBase}/scan-feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scan_id: result.scan_id || null,
          client_scan_id: String(result.id || ""),
          verdict: choice,
          predicted_level: result.risk_level,
          risk_score: Number(result.risk_score) || 0,
          source_type: result.source_type || "unknown",
          original_filename: result.original_filename || null,
          note: note.trim() || null,
          highlighted_terms: result.highlighted_terms || [],
          urls: (result.phishvn_urls || []).map((item) => item.url || item.normalized_url).filter(Boolean),
        }),
      });
      if (!response.ok) throw new Error("feedback_failed");
      setStatus("sent");
    } catch {
      setStatus("error");
    }
  }

  if (status === "sent") return <section className="scan-feedback-card is-sent"><span>✓</span><div><strong>{en ? "Thank you for validating this result" : "Cảm ơn bạn đã xác nhận kết quả"}</strong><p>{en ? "The feedback is queued for expert review and model evaluation." : "Phản hồi đã được đưa vào hàng chờ để kiểm định và đánh giá mô hình."}</p></div></section>;
  return (
    <section className="scan-feedback-card">
      <header><h3>{en ? "Was this result accurate?" : "Kết quả này có chính xác không?"}</h3></header>
      <div className="scan-feedback-options">{options.map(([value, label, description]) => <button type="button" title={description} aria-pressed={choice === value} className={`feedback-${value} ${choice === value ? "active" : ""}`} onClick={() => { setChoice(value); setStatus("idle"); }} key={value}>{label}</button>)}</div>
      {choice && <div className="scan-feedback-detail"><textarea value={note} onChange={(event) => setNote(event.target.value)} maxLength={1000} placeholder={en ? "Optional: tell us what was right or wrong" : "Không bắt buộc: cho biết điểm nào đúng hoặc chưa đúng"} /><button type="button" onClick={submitFeedback} disabled={status === "sending"}>{status === "sending" ? (en ? "Sending..." : "Đang gửi...") : (en ? "Submit feedback" : "Gửi phản hồi")}</button></div>}
      {status === "error" && <p className="scan-feedback-error">{en ? "Could not save feedback. Please try again." : "Chưa lưu được phản hồi. Vui lòng thử lại."}</p>}
    </section>
  );
}

function ResultConsole({ result, apiBase, language, mediaFile, imageSource }) {
  const en = language === "en";
  const insufficient = hasInsufficientUrlEvidence(result);
  const score = Math.min(100, Math.max(0, Number(result.risk_score) || 0));
  const levelLabels = en
    ? { an_toan: "Low risk", nghi_ngo: "Needs verification", nguy_hiem: "High scam risk" }
    : { an_toan: "Nguy cơ thấp", nghi_ngo: "Đáng nghi — cần xác minh", nguy_hiem: "Nguy cơ lừa đảo cao" };
  const level = insufficient ? (en ? "Not enough data" : "Chưa đủ dữ liệu") : levelLabels[result.risk_level] || result.risk_level;
  const levelCopy = insufficient ? { title: level, icon: "?" } : (en ? {
    an_toan: { title: "No strong scam sign detected", icon: "✓" },
    nghi_ngo: { title: "Suspicious — verify before acting", icon: "!" },
    nguy_hiem: { title: "High scam risk — stop & verify", icon: "!" },
  } : {
    an_toan: { title: "Chưa phát hiện dấu hiệu lừa đảo mạnh", icon: "✓" },
    nghi_ngo: { title: "Nội dung đáng nghi — đừng vội làm theo", icon: "!" },
    nguy_hiem: { title: "Cảnh báo nguy cơ lừa đảo cao!", icon: "!" },
  })[result.risk_level] || {};
  const suspiciousUrls = (result.phishvn_urls || [])
    .filter((item) => Number(item.risk_score ?? 100) >= 25)
    .map((item) => item.url || item.normalized_url);
  const hasGradcamPayload = Object.prototype.hasOwnProperty.call(result, "image_model_gradcam");
  const gradcam = result.image_model_gradcam || {};
  const gradcamTarget = gradcam.target_class || result.image_model_label || "unavailable";
  const gradcamTargetScore = Math.min(100, Math.max(0, Number(gradcam.target_score) || 0));
  const gradcamTargetLabel = gradcamTarget === "phishing"
    ? (en ? "Phishing" : "Phishing / giả mạo")
    : gradcamTarget === "legitimate"
      ? (en ? "Legitimate" : "Hợp lệ")
      : (en ? "Unavailable" : "Chưa có kết quả");
  const vlm = result.vlm_analysis || {};
  const aiExplanationItems = Array.isArray(vlm.explanation_items) ? vlm.explanation_items : [];
  const hasAiExplanation = vlm.explanation_source === "vision_language_model"
    && aiExplanationItems.length > 0;
  const breakdown = result.analysis_breakdown || {};
  const highlights = Array.isArray(breakdown.highlights) ? breakdown.highlights : [];
  const explanationComponents = Array.isArray(breakdown.components) ? breakdown.components : [];
  const annotations = Array.isArray(result.image_annotations) ? result.image_annotations : [];
  const dimensions = result.image_dimensions;
  const canAnnotate = Boolean(result.source_type === "image" && imageSource && dimensions?.width && dimensions?.height);
  const markerUnit = canAnnotate ? Math.max(dimensions.width, dimensions.height) / 100 : 10;
  const qrDetails = Array.isArray(result.qr_details) ? result.qr_details : [];

  const assistantEvidence = hasAiExplanation
    ? aiExplanationItems
    : explanationComponents.flatMap((component) => {
      const findings = Array.isArray(component.findings) ? component.findings : [];
      if (!findings.length) return [{ observation: component.title, why_risky: component.summary }];
      return findings.map((finding) => ({
        observation: component.title,
        why_risky: `${component.summary || ""}${component.summary ? " " : ""}${finding}`,
      }));
    });

  return (
    <section className="scan-result-console">
      <header className="scan-result-header">
        <div className="scan-result-heading">
          <span className="scan-result-live"><i /> {en ? "ANALYSIS COMPLETE" : "ĐÃ KIỂM TRA XONG"}</span>
          <h2>{en ? "Safety check result" : "Kết quả kiểm tra an toàn"}</h2>
          <p>{en ? "Read the summary and recommended action below before clicking, replying or sending money." : "Đọc kỹ phần tóm tắt và hướng dẫn xử lý bên dưới trước khi bấm link, trả lời hay chuyển tiền."}</p>
          <span className={`scan-level-badge ${result.risk_level}`}>{en ? "Assessment" : "Đánh giá"}: <strong>{level}</strong></span>
        </div>
        <div className="scan-result-header-actions">
          <button type="button" className="scan-report-button" onClick={() => exportScanReport(result, language)}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v11m0 0 4-4m-4 4-4-4M5 17v3h14v-3" /></svg>
            <span>{en ? "Export PDF" : "Xuất báo cáo PDF"}</span>
          </button>
          <div className={`scan-result-score level-${result.risk_level || "an_toan"}`} style={{ "--scan-score": `${insufficient ? 0 : score * 3.6}deg` }} aria-label={insufficient ? level : en ? `Risk score ${score} out of 100` : `Điểm rủi ro ${score} trên 100`}>
            <div><small>{en ? "RISK" : "RỦI RO"}</small><span><strong>{insufficient ? "—" : score}</strong>{!insufficient && <small>/100</small>}</span></div>
          </div>
        </div>
      </header>

      <section className={`scan-plain-verdict ${result.risk_level}`}>
        <span>{levelCopy.icon || "i"}</span>
        <div className="scan-verdict-copy">
          <small>{en ? "SUMMARY IN PLAIN LANGUAGE" : "TÓM TẮT DỄ HIỂU"}</small>
          <h3>{levelCopy.title || level}</h3>
          <p>{breakdown.verdict?.reason || result.explanation || (en ? "The system summarizes the signals used for this result." : "Hệ thống tổng hợp các tín hiệu đã dùng để đưa ra kết quả.")}</p>
          {highlights.length > 0 && (
            <ul className="scan-key-highlights">
              {highlights.map((item, idx) => (
                <li key={`${item.title}-${idx}`} className={`highlight-${item.severity || "warning"}`}>
                  <strong>{item.title}:</strong> {item.detail}
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {result.suggested_action && (
        <section className={`scan-primary-action action-${result.risk_level || "an_toan"}`}>
          <span>{result.risk_level === "nguy_hiem" ? "!" : "✓"}</span>
          <div>
            <small>{en ? "WHAT YOU SHOULD DO NOW" : "BẠN NÊN LÀM GÌ NGAY LÚC NÀY"}</small>
            <strong>{en ? "Recommended safe action" : "Hướng dẫn xử lý an toàn"}</strong>
            <p>{result.suggested_action}</p>
          </div>
        </section>
      )}

      {result.source_type === "image" && imageSource && (
        <section className="scan-image-review-card" aria-label={en ? "Inspected image and highlighted regions" : "Ảnh đã kiểm tra và vùng đáng chú ý"}>
          <header className="scan-image-review-header">
            <div>
              <span>{en ? "IMAGE INSPECTION" : "SOI CHI TIẾT HÌNH ẢNH"}</span>
              <h3>{en ? "Highlighted areas on your image" : "Các vùng chữ / đường dẫn đáng chú ý trên ảnh"}</h3>
            </div>
            {annotations.length > 0 && (
              <b className="scan-image-review-badge">
                {en ? `${annotations.length} area(s) marked` : `Đã khoanh ${annotations.length} vị trí`}
              </b>
            )}
          </header>
          <div className={`scan-image-review-grid ${annotations.length ? "has-annotations" : "single"}`}>
            <div className="scan-image-review-canvas">
              {canAnnotate ? (
                <svg
                  className="scan-annotated-image"
                  viewBox={`0 0 ${dimensions.width} ${dimensions.height}`}
                  preserveAspectRatio="xMidYMid meet"
                  role="img"
                  aria-label={en ? `Analyzed image with ${annotations.length} areas to review` : `Ảnh đã phân tích, phát hiện ${annotations.length} vùng cần chú ý`}
                >
                  <image href={imageSource} width={dimensions.width} height={dimensions.height} />
                  {annotations.map((region, index) => {
                    const badgeX = Math.max(region.left, markerUnit * 1.35);
                    const badgeY = Math.max(region.top, markerUnit * 1.35);
                    return (
                      <g className={`scan-image-annotation ${region.severity || "warning"}`} key={`${region.label}-${index}`}>
                        <rect x={region.left} y={region.top} width={region.width} height={region.height} rx={markerUnit * 0.45} />
                        <circle cx={badgeX} cy={badgeY} r={markerUnit * 1.25} />
                        <text x={badgeX} y={badgeY} fontSize={markerUnit * 1.3}>{index + 1}</text>
                        <title>{`${region.label}: ${region.reason}`}</title>
                      </g>
                    );
                  })}
                </svg>
              ) : (
                <img src={imageSource} alt={en ? "Inspected image" : "Ảnh đã gửi kiểm tra"} />
              )}
            </div>
            {annotations.length > 0 && (
              <ol className="scan-image-annotation-legend">
                {annotations.map((region, index) => (
                  <li key={`${region.label}-${index}`} className={`legend-${region.severity || "warning"}`}>
                    <span className="legend-index">{index + 1}</span>
                    <div>
                      <strong>“{region.label}”</strong>
                      <p>{region.reason}</p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </section>
      )}

      {(qrDetails.length > 0 || result.qr_codes?.length > 0) && (
        <section className="scan-qr-explain-card" aria-label={en ? "Decoded QR code details" : "Giải mã nội dung mã QR"}>
          <header>
            <span>QR CODE</span>
            <h3>{en ? "What is hidden inside the QR code?" : "Bên trong mã QR này chứa gì?"}</h3>
          </header>
          <div className="scan-qr-explain-list">
            {(qrDetails.length > 0 ? qrDetails : result.qr_codes.map((raw) => ({ raw, label_vi: "Nội dung mã QR", summary: raw, warning: "" }))).map((qr, idx) => (
              <article key={`${qr.raw}-${idx}`} className={`scan-qr-item kind-${qr.kind || "text_qr"}`}>
                <strong>{qr.label_vi}</strong>
                <p>{qr.summary}</p>
                {qr.warning && <p className="scan-qr-warning">{qr.warning}</p>}
              </article>
            ))}
          </div>
        </section>
      )}

      {result.email_analysis && (
        <section className="scan-email-report" aria-label={en ? "Email header and attachment check" : "Kiểm tra người gửi và tệp đính kèm email"}>
          <header>
            <span>EMAIL CHECK</span>
            <h3>{en ? "Email sender & attachment inspection" : "Kiểm tra người gửi & tệp đính kèm Email"}</h3>
          </header>
          <dl className="web-report-facts">
            <div><dt>{en ? "Subject" : "Tiêu đề"}</dt><dd>{result.email_analysis.subject || "—"}</dd></div>
            <div><dt>{en ? "From (Declared)" : "Người gửi hiển thị (From)"}</dt><dd>{result.email_analysis.from || "—"}</dd></div>
            <div><dt>{en ? "Reply-To" : "Địa chỉ nhận trả lời (Reply-To)"}</dt><dd>{result.email_analysis.reply_to || (en ? "Same as sender" : "Trùng người gửi")}</dd></div>
          </dl>
          {result.email_analysis.findings?.length > 0 && (
            <ul className="web-report-findings">
              {result.email_analysis.findings.map((finding, index) => <li key={index}>{finding}</li>)}
            </ul>
          )}
          {result.email_analysis.attachments?.length > 0 && (
            <div className="scan-email-attachments">
              <strong>{en ? "Attachments found (not opened):" : "Tệp đính kèm phát hiện (không mở tự động):"}</strong>
              <ul>
                {result.email_analysis.attachments.map((item, index) => <li key={index}><code>{item.filename}</code> · {item.content_type}</li>)}
              </ul>
            </div>
          )}
          <small className="web-report-caution">{en ? "Uploaded .eml headers can be forged; sender SPF/DKIM cryptographic signatures are not verified offline." : "Lưu ý: Thông tin người gửi trong file .eml có thể bị làm giả; không mở tệp đính kèm lạ khi chưa xác nhận với người gửi."}</small>
        </section>
      )}

      <WebpageReport result={result} apiBase={apiBase} language={language} />
      <MediaReport result={result} file={mediaFile} language={language} />

      <details className="check-text-disclosure">
        <summary>{en ? "View recognized text & highlighted phrases" : "Xem toàn bộ văn bản & cụm từ bị đánh dấu"}<span aria-hidden="true">⌄</span></summary>
        <div className="scan-highlighted-text">
          <HighlightedContent text={result.extracted_text} terms={result.highlighted_terms} urls={suspiciousUrls} language={language} />
        </div>
        {(result.highlighted_terms?.length > 0 || suspiciousUrls.length > 0) && (
          <p className="scan-highlight-note">{en ? "Highlighted words and links need attention." : "Từ khóa và đường link tô màu vàng là các dấu hiệu bạn cần đặc biệt lưu ý."}</p>
        )}
      </details>

      <section className={`scan-gemini-explanation ${hasAiExplanation && !highlights.length ? "has-analysis" : "ask-only"}`}>
        <header>
          <div>
            <small>{hasAiExplanation && vlm.model_name ? `SCAM DETECTOR AI · ${vlm.model_name}` : "SCAM DETECTOR AI"}</small>
            <h3>{en ? "Need specifics on a detail? Ask AI" : "Cần hỏi sâu thêm một chi tiết? Bấm Hỏi AI"}</h3>
          </div>
          <AiExplanationAssistant key={result.id || result.created_at || result.scan_id || "result"} result={result} apiBase={apiBase} language={language} evidence={assistantEvidence} />
        </header>
        {hasAiExplanation && !highlights.length ? (
          <ol className="scan-ai-evidence-list">
            {aiExplanationItems.map((item, index) => (
              <li key={`${item.observation}-${index}`}>
                <strong>{item.observation}</strong>
                <p>{item.why_risky}</p>
              </li>
            ))}
          </ol>
        ) : (
          <p>{en
            ? "AI answers directly from the exact phrases, domains, QR data, or timestamps detected above."
            : "AI trả lời ngắn gọn, chỉ rõ đúng cụm chữ, tên miền, mã QR hoặc mốc giây trong mẫu vừa quét."}</p>
        )}
      </section>

      <details className="scan-evidence-disclosure">
        <summary>
          <div>
            <h3>{en ? "Evidence and explanation" : "Bằng chứng và giải thích"}</h3>
          </div>
          <span className="scan-evidence-toggle-text">
            <i aria-hidden="true">+</i>
          </span>
        </summary>
        <div className="scan-evidence-disclosure-body">
          {explanationComponents.length > 0 ? (
            <div className="scan-explanation-components">
              {explanationComponents.map((component, index) => (
                <article className={component.status || "safe"} key={`${component.key || component.title}-${index}`}>
                  <span className="scan-explanation-number">{String(index + 1).padStart(2, "0")}</span>
                  <div>
                    <div className="scan-explanation-component-title">
                      <strong>{component.title}</strong>
                      <b>{component.score}/100 · {component.status_label}</b>
                    </div>
                    <p>{component.summary}</p>
                    {Array.isArray(component.findings) && component.findings.length > 0 && (
                      <ul>{component.findings.map((finding, findingIndex) => <li key={`${finding}-${findingIndex}`}>{finding}</li>)}</ul>
                    )}
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="scan-explanation-fallback">
              {String(result.explanation || "").split("\n").filter(Boolean).map((line, index) => <p key={`${line}-${index}`}>{line}</p>)}
            </div>
          )}
        </div>
      </details>

      {result.source_type === "image" && (
        <details className={`scan-gradcam-card scan-technical-disclosure ${gradcam.available ? "available" : "unavailable"}`}>
          <summary>
            <div>
              <h3>{en ? "Image analysis" : "Phân tích hình ảnh"}</h3>
            </div>
            <span><i aria-hidden="true">+</i></span>
          </summary>

          <div className="scan-gradcam-body">
            <header>
              <div>
                <small>PYTORCH GRAD-CAM · RESNET18</small>
                <h3>{en ? "Why did the image model make this prediction?" : "Vì sao mô hình ảnh đưa ra dự đoán này?"}</h3>
              </div>
              <span>{gradcamTargetLabel} · {gradcamTargetScore}%</span>
            </header>

            {gradcam.available && gradcam.image_url ? (
              <>
              <div className="scan-gradcam-comparison">
                {result.image_url && (
                  <figure>
                    <img src={`${apiBase}${result.image_url}`} alt={en ? "The image submitted for this check" : "Ảnh được gửi trong lần kiểm tra này"} />
                    <figcaption>{en ? "Image submitted for this check" : "Ảnh gốc của lần kiểm tra này"}</figcaption>
                  </figure>
                )}
                <figure>
                  <img src={`${apiBase}${gradcam.image_url}`} alt={en ? `Grad-CAM map for the ${gradcamTarget} prediction` : `Bản đồ Grad-CAM cho dự đoán ${gradcamTargetLabel}`} />
                  <figcaption>{en ? `Grad-CAM for class: ${gradcamTargetLabel}` : `Grad-CAM giải thích lớp: ${gradcamTargetLabel}`}</figcaption>
                </figure>
              </div>
              <div className="scan-gradcam-legend" aria-label={en ? "Grad-CAM color scale" : "Thang màu Grad-CAM"}>
                <span>{en ? "Lower contribution" : "Ít tác động"}</span><i /><span>{en ? "Higher contribution" : "Tác động mạnh"}</span>
              </div>
              </>
            ) : (
              <div className="scan-gradcam-unavailable">
                <strong>{en ? "No Grad-CAM map is available for this check" : "Chưa tạo được bản đồ Grad-CAM cho lần kiểm tra này"}</strong>
                <p>{gradcam.note || (!hasGradcamPayload
                  ? (en
                    ? "This result came from an older backend response. Restart the backend, then scan the image again."
                    : "Kết quả này được trả từ backend phiên bản cũ. Hãy khởi động lại backend rồi quét lại ảnh.")
                  : (en
                    ? "The ResNet18 image model or Grad-CAM dependency was unavailable."
                    : "Model ResNet18 hoặc thư viện Grad-CAM chưa sẵn sàng."))}</p>
              </div>
            )}
          </div>
        </details>
      )}

      {result.document_info && (
        <div className="scan-readable-content">
          <div className="scan-document-summary">
            <span>PDF</span>
            <div><strong>{result.document_info.processed_pages}/{result.document_info.page_count} {en ? "pages read" : "trang đã đọc"}</strong><small>{result.document_info.truncated ? (en ? "Limited to the first 10 pages" : "Giới hạn xử lý 10 trang đầu") : (en ? "Entire document processed" : "Đã xử lý toàn bộ tài liệu")}</small></div>
          </div>
        </div>
      )}

      <ResultFeedback result={result} apiBase={apiBase} language={language} />

    </section>
  );
}

export default function ScanPage({
  me,
  scanMode,
  setScanMode,
  categories,
  selectedCategoryId,
  setSelectedCategoryId,
  onSubmit,
  onContentSubmit,
  imagePreview,
  onImageSelect,
  textInput,
  setTextInput,
  urlInput,
  setUrlInput,
  documentFile,
  token,
  mediaFile,
  mediaStatus,
  handleMediaSelect,
  handleDocumentSelect,
  onOpenCamera,
  loading,
  isCameraOpen,
  cameraStream,
  cameraError,
  videoRef,
  onCapturePhoto,
  onCloseCamera,
  result,
  apiBase,
  backendStatus,
  language = "vi",
}) {
  const en = language === "en";
  const imageSource = imagePreview || (result?.image_url ? `${apiBase}${result.image_url}` : "");
  const textPreview = scanMode === "text"
    ? textInput.trim().slice(0, 180)
    : scanMode === "url" ? urlInput.trim().slice(0, 180) : "";
  const urlIsValid = isValidUrlOrDomain(urlInput);
  const sourceReady = scanMode === "image"
    ? Boolean(imagePreview)
    : scanMode === "text"
      ? Boolean(textInput.trim())
      : scanMode === "url"
        ? urlIsValid
        : scanMode === "media" ? Boolean(mediaFile) : Boolean(documentFile);
  const canUseSmeEmail = me?.role === "admin" || me?.account_type === "sme";
  useEffect(() => {
    if (!canUseSmeEmail && scanMode === "email") {
      setScanMode("image");
    }
  }, [canUseSmeEmail, scanMode, setScanMode]);
  const modes = [
    ["image", en ? "Image & QR" : "Ảnh & QR", "▣"],
    ["media", en ? "Audio & Video" : "Âm thanh & Video", "♫"],
    ["text", en ? "Message" : "Tin nhắn", "≡"],
    ...(canUseSmeEmail ? [["email", "Email (SME)", "@"]] : []),
    ["url", en ? "Link" : "Đường link", "⌁"],
    ["pdf", en ? "Document" : "Tài liệu", "▤"],
  ];

  return (
    <div className={`scan-experience scan-redesign ${loading ? "loading" : ""} ${result ? "has-result" : ""} ${sourceReady ? "has-source" : ""}`}>
      <div className="check-stage">
      <section className="check-intro">
        <div>
          <span className="check-kicker">{en ? "A MOMENT TO CHECK. A SAFER CHOICE." : "CHẬM MỘT NHỊP. AN TOÀN HƠN."}</span>
          <h2>{en ? "Something feels wrong?" : "Có gì đó không ổn?"}<br /><em>{en ? "Check before you trust." : "Kiểm tra trước khi tin."}</em></h2>
          <p>{en ? "A strange message, an unfamiliar link, a tempting offer. Take a moment to check before clicking or sending money." : "Một tin nhắn lạ, một đường link mới, một lời mời hấp dẫn. Dành chút thời gian kiểm tra trước khi bấm vào hay chuyển tiền."}</p>
        </div>
        <div className="check-intro-mark" aria-hidden="true"><svg viewBox="0 0 120 140"><path d="M60 7 108 25v40c0 31-20 53-48 68C32 118 12 96 12 65V25Z" /><path d="m37 68 16 16 31-35" /></svg></div>
      </section>

      {["offline", "waking"].includes(backendStatus?.state) && (
        <div className="backend-offline-banner" role="alert">
          <span>!</span>
          <div><strong>{en ? "The scanner is waking up" : "Máy chủ phân tích đang khởi động"}</strong><small>{en ? "You can still press Analyze now. The first check may take up to a minute." : "Bạn vẫn có thể bấm Phân tích ngay. Lượt đầu tiên có thể cần chờ khoảng một phút."}</small></div>
        </div>
      )}

      <div className="scan-workbench check-workbench">
        <section className="scan-control-panel panel">
          <header className="check-form-heading">
            <h3>{en ? "What would you like to check?" : "Bạn cần kiểm tra gì?"}</h3>
            <p>{en ? "Choose a type below to get started." : "Chọn loại nội dung bên dưới để bắt đầu."}</p>
          </header>

          <div className="scan-source-tabs" role="tablist" aria-label={en ? "Choose content source" : "Chọn nguồn cần kiểm tra"}>
            {modes.map(([value, label, icon]) => (
              <button
                type="button"
                role="tab"
                aria-selected={scanMode === value}
                className={scanMode === value ? "active" : ""}
                key={value}
                onClick={() => setScanMode(value)}
              >
                <span>{icon}</span>{label}
              </button>
            ))}
          </div>

          <form onSubmit={scanMode === "image" ? onSubmit : onContentSubmit} className="scan-control-form">
            {scanMode === "media" && <div>
              <label className={`scan-upload-zone ${mediaFile ? "has-file" : ""}`}>
                <input type="file" accept=".mp3,.wav,.m4a,.mp4,.mov,.webm,.ogg,.flac,.mkv" onChange={handleMediaSelect} />
                <span className="scan-upload-icon">♫</span>
                <strong>{mediaFile ? mediaFile.name : (en ? "Choose a call recording or video" : "Chọn bản ghi cuộc gọi hoặc video")}</strong>
                <small>{en ? "UP TO 30 MB · 3 MINUTES · VIETNAMESE SPEECH" : "TỐI ĐA 30 MB · 3 PHÚT · LỜI NÓI TIẾNG VIỆT"}</small>
              </label>
              <span className="media-upload-note">{en ? "Check speech plus text/QR on sampled video frames. View suspicious requests, timestamps and danger levels. Voice/face deepfake authenticity is not verified." : "Kiểm tra lời nói cùng chữ/QR trên khung hình video lấy mẫu. Chỉ ra yêu cầu đáng ngờ, mốc thời gian và mức nguy hiểm. Chưa kiểm định deepfake giọng nói/khuôn mặt."}</span>
              {loading && mediaStatus && <div className="media-processing-status" role="status" aria-live="polite">
                <strong>{mediaStatus.stage}</strong>
                {Number.isFinite(mediaStatus.progress) && <progress max="100" value={mediaStatus.progress} aria-label={en ? "Processing progress" : "Tiến trình xử lý"} />}
                <small>{en ? "The file is processed in the background. Keep this tab open; do not upload it again while waiting." : "File đang xử lý nền. Giữ tab này mở, không cần tải lại file trong lúc chờ."}</small>
              </div>}
            </div>}
            {scanMode === "image" && (
              <label className={`scan-upload-zone ${imagePreview ? "has-file" : ""}`}>
                <input type="file" accept="image/*" onChange={onImageSelect} />
                {imagePreview ? <img className="check-upload-preview" src={imagePreview} alt={en ? "Selected image" : "Ảnh đã chọn"} /> : <span className="scan-upload-icon">
                  <svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 22V7m0 0-6 6m6-6 6 6M6 20v5h20v-5" /></svg>
                </span>}
                <strong>{imagePreview ? (en ? "Image selected · Click to change" : "Đã chọn ảnh · Bấm để đổi ảnh") : (en ? "Select an image to check" : "Chọn ảnh cần kiểm tra")}</strong>
                <small>JPG · PNG · WEBP · {en ? "AUTOMATIC QR SCAN" : "TỰ ĐỘNG QUÉT QR"}</small>
                <div className="scan-upload-corners"><i /><i /><i /><i /></div>
              </label>
            )}

            {scanMode === "text" && (
              <label className="scan-direct-input">
                <span>{en ? "Paste an SMS, email or chat message" : "Dán nội dung SMS, email hoặc đoạn chat"}</span>
                <textarea
                  value={textInput}
                  onChange={(event) => setTextInput(event.target.value)}
                  maxLength="20000"
                  rows="9"
                  placeholder={en ? "Example: Your account will be locked. Visit this link to verify..." : "Ví dụ: Tài khoản của quý khách sẽ bị khóa. Truy cập đường dẫn sau để xác minh..."}
                />
                <small>{textInput.length.toLocaleString(en ? "en-US" : "vi-VN")} / 20,000 {en ? "characters" : "ký tự"}</small>
              </label>
            )}

            {scanMode === "url" && (
              <label className="scan-direct-input scan-url-input">
                <span>{en ? "Enter a URL or domain to check" : "Nhập URL hoặc tên miền cần kiểm tra"}</span>
                <div><b>URL</b><input value={urlInput} onChange={(event) => setUrlInput(event.target.value)} aria-invalid={Boolean(urlInput.trim()) && !urlIsValid} placeholder="https://example.com/xac-minh-tai-khoan" /></div>
                <small className={urlInput.trim() && !urlIsValid ? "scan-input-error" : ""}>
                  {urlInput.trim() && !urlIsValid
                    ? (en ? "Enter a valid URL or domain, such as https://example.com/login." : "Hãy nhập URL hoặc tên miền hợp lệ, ví dụ https://example.com/login.")
                    : (en ? "Open the website in a separate browser, read its displayed content and capture a screenshot to explain the risk." : "Hệ thống tự mở website bằng trình duyệt riêng, đọc nội dung hiển thị và chụp ảnh để giải thích mức độ rủi ro.")}
                </small>
              </label>
            )}

            {scanMode === "email" && <label className="scan-upload-zone">
              <input type="file" accept=".eml,message/rfc822" onChange={handleDocumentSelect} />
              <span className="scan-upload-icon">@</span>
              <strong>{documentFile?.name || (en ? "Choose an email file" : "Chọn file email")}</strong>
              <small>EML · {en ? "UP TO 5 MB · SENDER / REPLY-TO / ATTACHMENTS" : "TỐI ĐA 5 MB · NGƯỜI GỬI / REPLY-TO / TỆP ĐÍNH KÈM"}</small>
            </label>}
            {scanMode === "pdf" && (
              <label className={`scan-upload-zone scan-pdf-zone ${documentFile ? "has-file" : ""}`}>
                <input type="file" accept="application/pdf,.pdf" onChange={handleDocumentSelect} />
                <span className="scan-upload-icon"><b>PDF</b></span>
                <strong>{documentFile ? documentFile.name : (en ? "Choose an invoice or PDF notice" : "Chọn hóa đơn hoặc giấy báo PDF")}</strong>
                <small>{en ? "UP TO 15 MB · 10 PAGES · SCANNED PDF SUPPORTED" : "TỐI ĐA 15 MB · 10 TRANG · HỖ TRỢ PDF SCAN"}</small>
                <div className="scan-upload-corners"><i /><i /><i /><i /></div>
              </label>
            )}

            <div className="scan-input-actions">
              {scanMode === "image" ? (
                <button type="button" className="scan-camera-button" onClick={onOpenCamera}>
                  <span>◎</span> {en ? "Use camera" : "Chụp bằng camera"}
                </button>
              ) : <span className="check-input-hint">{en ? "Ready when you are." : "Kiểm tra trước, an tâm hơn."}</span>}
              <button className="scan-launch-button" disabled={loading || !sourceReady}>
                {loading ? <><i /> {en ? "Checking..." : "Đang kiểm tra..."}</> : <>{en ? "Check now" : "Kiểm tra ngay"} <span>↗</span></>}
              </button>
            </div>
            <p className="scan-safe-browsing-notice">
              {en
                ? "URLs found in submitted content may be sent to Google Safe Browsing for threat-list checking. A missing match does not guarantee safety."
                : "URL tìm thấy trong nội dung có thể được gửi tới Google Safe Browsing để đối chiếu danh sách đe dọa. Không có kết quả khớp không bảo đảm URL an toàn."}
            </p>
          </form>

        </section>

        <details className="mobile-scan-guide">
          <summary>{en ? "How to check safely" : "Cách kiểm tra an toàn"}</summary>
          <ol>
            <li>{en ? "Choose the original image, message, link or PDF." : "Chọn ảnh gốc, tin nhắn, đường link hoặc PDF."}</li>
            <li>{en ? "Read the warning signs and explanation." : "Đọc dấu hiệu cảnh báo và phần giải thích."}</li>
            <li>{en ? "Verify through an official channel before responding." : "Xác minh qua kênh chính thức trước khi phản hồi."}</li>
          </ol>
        </details>
        <aside className="check-note">
          <span className="check-note-number">01 — 03</span>
          <h3>{en ? "Trust your instinct.\nCheck the details." : "Thấy đáng ngờ,\nđừng vội làm theo."}</h3>
          <ol>
            <li><span>01</span><div><strong>{en ? "Send what you received" : "Gửi đúng nội dung bạn nhận"}</strong><p>{en ? "Use the original image, message or link." : "Ảnh chụp đoạn chat, tin nhắn hay đường link đều được."}</p></div></li>
            <li><span>02</span><div><strong>{en ? "Read the explanation" : "Đọc giải thích từ Scam Detector"}</strong><p>{en ? "Understand the warning signs. Ask AI if anything is unclear." : "Hiểu dấu hiệu đáng ngờ. Chưa rõ chỗ nào, bấm AI Hỏi ngay chỗ đó."}</p></div></li>
            <li><span>03</span><div><strong>{en ? "Choose your next step" : "Biết bước tiếp theo nên làm"}</strong><p>{en ? "Review the recommended action before responding." : "Xem cách xử lý an toàn trước khi trả lời hoặc giao dịch."}</p></div></li>
          </ol>
          <p className="check-note-foot">{en ? "Never share a password or OTP to verify an account." : "Không cung cấp mật khẩu hoặc mã OTP để xác minh tài khoản."}</p>
        </aside>
      </div>
      </div>

      {result && <ResultConsole result={result} apiBase={apiBase} language={language} mediaFile={mediaFile} imageSource={imageSource} />}
      {result && <ExplanationRating key={result.scan_id || result.created_at} result={result} token={token} apiBase={apiBase} language={language} />}

      {isCameraOpen && (
        <div className="camera-modal-backdrop scan-camera-backdrop">
          <section className="camera-modal scan-camera-modal" role="dialog" aria-modal="true" aria-labelledby="camera-title">
            <header className="scan-camera-header">
              <div><span className="scan-banner-live"><i /> {en ? "CAMERA ACTIVE" : "CAMERA ĐANG HOẠT ĐỘNG"}</span><h3 id="camera-title">{en ? "Take a photo to check" : "Chụp ảnh kiểm tra"}</h3></div>
              <button type="button" onClick={onCloseCamera} aria-label={en ? "Close camera" : "Đóng camera"}>×</button>
            </header>
            <div className="scan-camera-viewport">
              {cameraStream ? <video ref={videoRef} className="camera-video" autoPlay playsInline muted /> : <p className="camera-error">{cameraError}</p>}
              {cameraStream && <><div className="scan-hud-grid" /><div className="scan-beam" /><span className="scan-lock lock-tl" /><span className="scan-lock lock-tr" /><span className="scan-lock lock-bl" /><span className="scan-lock lock-br" /></>}
            </div>
            {cameraStream && cameraError && <p className="camera-error">{cameraError}</p>}
            <div className="camera-actions">
              <button type="button" onClick={onCapturePhoto} disabled={!cameraStream}>{en ? "Capture and use photo" : "Chụp và sử dụng ảnh"}</button>
              <button type="button" className="ghost" onClick={onCloseCamera}>{en ? "Cancel" : "Hủy"}</button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
