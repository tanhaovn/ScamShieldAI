import { useEffect, useRef, useState } from "react";
import "./MediaReport.css";

const time = (value) => `${Math.floor(value / 60)}:${String(Math.floor(value % 60)).padStart(2, "0")}`;
const timeSpan = (start, end, en) => {
  if (Math.abs((Number(end) || 0) - (Number(start) || 0)) < 0.5) {
    return `${en ? "At" : "Tại"} ${time(start || 0)}`;
  }
  return `${time(start || 0)}–${time(end || 0)}`;
};

export default function MediaReport({ result, file, language }) {
  const player = useRef(null);
  const [source, setSource] = useState("");
  useEffect(() => {
    if (!file) { setSource(""); return; }
    const url = URL.createObjectURL(file);
    setSource(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  const media = result?.media_analysis;
  if (!media) return null;
  const en = language === "en";
  const hold = media.conversation?.decision === "hold_for_verification";
  const severityLabels = en ? { critical: "Very high", high: "High", medium: "Needs verification", low: "Few signals found" } : { critical: "Rất cao", high: "Cao", medium: "Cần xác minh", low: "Chưa thấy dấu hiệu mạnh" };
  const video = media.video;
  const seek = (start) => {
    if (player.current) { player.current.currentTime = start; player.current.play().catch(() => {}); }
  };
  return <section className={`media-report severity-${media.severity || "low"}`}>
    <header><span>{video ? (en ? "VIDEO & SPEECH ANALYSIS" : "PHÂN TÍCH VIDEO & LỜI NÓI") : (en ? "CALL ANALYSIS" : "PHÂN TÍCH CUỘC GỌI")}</span>
      <h3>{media.summary || (hold ? (en ? "Hold for verification" : "Tạm dừng để xác minh") : (en ? "Review the conversation" : "Kiểm tra nội dung hội thoại"))}</h3>
      <div className="media-risk-summary"><strong>{en ? "Danger level" : "Mức nguy hiểm"}: {severityLabels[media.severity] || severityLabels.low} · {result.risk_score}/100</strong><span>{en ? "Evidence-based warning score, not the probability of fraud." : "Điểm cảnh báo theo bằng chứng, không phải xác suất lừa đảo."}</span></div>
      <p>{result.suggested_action}</p>
      {media.assessment_status === "partial" && <p role="status" className="media-partial">{en ? "Some content could not be assessed. A low score cannot establish safety." : "Một phần nội dung chưa đọc được hoặc cần kiểm tra lại. Chưa đủ cơ sở xác nhận an toàn."} {media.speech_error}</p>}
    </header>
    <div className="media-report-grid">
      <section><h4>{en ? "Evidence with timestamps" : "Bằng chứng theo mốc thời gian"}</h4>
        {source && (file?.type?.startsWith("video/") || /\.(mp4|mov|mkv|webm)$/i.test(file?.name || "") ? <video ref={player} src={source} controls preload="metadata" /> : <audio ref={player} src={source} controls preload="metadata" />)}
        {!source && <p>{en ? "The original recording is not stored. Timestamps refer to the uploaded file." : "File ghi âm/video gốc không được lưu. Mốc thời gian tham chiếu bản ghi đã tải lên."}</p>}
        {(media.conversation?.evidence || []).map((item, index) => <article className={`media-evidence severity-card-${item.severity || "medium"}`} key={index}>
          <div className="media-evidence-head">
            <button type="button" disabled={!source} onClick={() => seek(item.start)} aria-label={`${en ? "Play at" : "Phát tại"} ${time(item.start)}`}>
              ▶ {timeSpan(item.start, item.end, en)}
            </button>
            <span className="media-evidence-source">
              {item.source === "video_frame" ? (en ? "VIDEO SCREEN" : "TRÊN MÀN HÌNH VIDEO") : (en ? "SPOKEN CALL" : "TRONG LỜI NÓI")} ·{" "}
              {item.severity === "high" ? (en ? "High risk" : "Rủi ro cao") : item.severity === "info" ? (en ? "Payment mention" : "Nhắc chuyển tiền") : (en ? "Needs verification" : "Cần cảnh giác")}
            </span>
          </div>
          <strong>{item.title}</strong>
          <blockquote>“{item.quote}”</blockquote>
          <p>{item.reason}</p>
        </article>)}
        {!media.conversation?.evidence?.length && <p>{en ? "No strong manipulation pattern was found in the recognized speech/frames. Always verify the caller independently before sending money." : "Chưa thấy câu thúc ép hay thao túng điển hình trong phần đọc được. Tuy nhiên nếu có yêu cầu tiền bạc, hãy tự gọi lại số quen thuộc để xác nhận."}</p>}
        {video && <section className="media-video-frames"><h4>{en ? "Inspected video frames" : "Các khung hình video đã kiểm tra"} · {video.sample_count || 0}</h4>
          <p>{en ? "Click any timestamp to jump the video to that exact frame." : "Bấm vào mốc thời gian trên từng khung hình để tua video tới đúng vị trí đó."}</p>
          {(video.warnings || []).map((warning, index) => <p className="media-partial" key={index}>{warning}</p>)}
          <div className="media-frame-grid">{(video.frames || []).map((frame, index) => <article key={index} className={`media-frame ${frame.risk_score >= 60 ? "is-danger" : frame.risk_score >= 25 ? "has-risk" : ""}`}>
            <div className="media-frame-top">
              <button type="button" disabled={!source} onClick={() => seek(frame.timestamp)}>▶ {en ? "Watch at" : "Xem tại"} {time(frame.timestamp)}</button>
              <span className={`media-frame-badge ${frame.risk_score >= 60 ? "danger" : frame.risk_score >= 25 ? "warning" : "safe"}`}>
                {frame.risk_score >= 60 ? (en ? `High risk · ${frame.risk_score}/100` : `Nguy hiểm · ${frame.risk_score}/100`) : frame.risk_score >= 25 ? (en ? `Review · ${frame.risk_score}/100` : `Đáng chú ý · ${frame.risk_score}/100`) : (en ? "Normal frame" : "Bình thường")}
              </span>
            </div>
            <svg viewBox={`0 0 ${frame.width} ${frame.height}`} role="img" aria-label={en ? `Video frame at ${time(frame.timestamp)}` : `Khung hình tại ${time(frame.timestamp)}`}>
              <image href={frame.thumbnail} width={frame.width} height={frame.height} />
              {(frame.regions || []).map((region, regionIndex) => <g key={regionIndex}><rect x={region.left} y={region.top} width={region.width} height={region.height} fill="rgba(255,180,0,.16)" stroke="#e64b34" strokeWidth="3" /><title>{region.label}: {region.reason}</title></g>)}
            </svg>
            <p>{frame.text || (en ? "No text detected on this frame" : "Khung hình không có dòng chữ nổi bật")}</p>
            {frame.qr_details?.length > 0 ? (
              <div className="media-frame-qr">
                {frame.qr_details.map((qr, qIdx) => (
                  <p key={qIdx}><strong>{qr.label_vi}:</strong> {qr.summary}</p>
                ))}
              </div>
            ) : (
              frame.qr_codes?.length > 0 && <p>{en ? "QR content (not opened)" : "Mã QR phát hiện"}: {frame.qr_codes.join(" · ")}</p>
            )}
          </article>)}</div>
        </section>}
      </section>
      <section><h4>{en ? "Separate assessments" : "Các đánh giá riêng biệt"}</h4>
        <dl><dt>{en ? "Speech recognition model" : "Mô hình chép lời"}</dt><dd>{media.transcription_model || "—"}</dd></dl>
        <p>{en ? "Timestamps locate speech segments. Listen again to verify amounts and access codes." : "Mốc thời gian theo đoạn nói. Nghe lại để xác nhận số tiền và mã truy cập."}</p>
        <dl><dt>{en ? "Voice / face deepfake" : "Giọng giả / khuôn mặt deepfake"}</dt><dd>{en ? "Not assessed" : "Chưa kiểm định"}</dd></dl>
        <p>{media.deepfake?.note}</p><p>{media.conversation?.policy_status}</p>
        <details open><summary>{en ? "Transcript" : "Bản chép lời tiếng Việt"} · {time(media.duration || 0)}</summary>
          <div className="media-transcript">{(media.segments || []).map((segment, index) => <div className={segment.risk_tags?.length ? "media-transcript-segment has-risk" : "media-transcript-segment"} key={index}><p><button type="button" disabled={!source} onClick={() => seek(segment.start)}>{time(segment.start)}–{time(segment.end)}</button> {segment.text} {segment.uncertain && <small>{en ? "Check transcription" : "Cần nghe lại để kiểm tra chữ"}</small>} {segment.needs_verification && <small>{en ? "Verify the numbers / access codes by listening" : "Nghe lại để xác nhận số tiền / mã truy cập"}</small>}</p>{segment.risk_tags?.map((tag) => <mark key={tag}>{tag}</mark>)}</div>)}</div>
        </details>
        <ul>{(media.limitations || []).map((item, index) => <li key={index}>{item}</li>)}</ul>
      </section>
    </div>
  </section>;
}
