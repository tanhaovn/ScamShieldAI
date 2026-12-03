import "./ResultGuidance.css";
import { evidenceKeyPoints } from "../utils/evidenceSummary";

function actionSteps(value) {
  if (typeof value !== "string") return [];
  return value.split(/(?:\r?\n|;)+|(?<=[.!?])\s+(?=[A-ZÀ-Ỹ])|,\s*(?=(?:không|hãy|nên|chặn|lưu|kiểm tra|liên hệ|xác minh|đổi|dừng|ngừng|báo cáo)(?:\s|$))|\s+và\s+(?=(?:nên|hãy)\s)/u)
    .map((step) => step.replace(/^\s*[-•]\s*/, "").trim()).filter(Boolean);
}

export default function ResultGuidance({ title, icon, explanation, highlights, action, riskLevel, language }) {
  const en = language === "en";
  const steps = actionSteps(action);
  const keyPoints = evidenceKeyPoints(highlights, en);
  return <div className={`result-guidance guidance-${riskLevel || "an_toan"}`}>
    <section className="guidance-verdict" aria-label={en ? "Conclusion" : "Kết luận"}>
      <header className="guidance-heading"><span className="guidance-section-number">01</span><h3>{en ? "Conclusion" : "Kết luận"}</h3></header>
      <div className="guidance-verdict-body"><span className="guidance-status-icon" aria-hidden="true">{icon || "i"}</span><div><h4>{title}</h4><p>{explanation}</p></div></div>
    </section>
    {highlights.length > 0 && <section className="guidance-reasons" aria-label={en ? "Explanation" : "Giải thích"}>
      <header className="guidance-heading"><span className="guidance-section-number">02</span><h3>{en ? "Explanation" : "Giải thích"}</h3></header>
      <ul className="guidance-key-points">{keyPoints.map((point) => <li key={point}>{point}</li>)}</ul>
      <details className="guidance-full-evidence"><summary>{en ? `View all ${highlights.length} details` : `Xem đầy đủ ${highlights.length} chi tiết`}</summary>
      <ol className="guidance-evidence-list">{highlights.map((item, index) => <li key={`${item.title}-${index}`}>
        <span className="guidance-evidence-number" aria-hidden="true">{index + 1}</span>
        <div><small>{en ? "Detected detail" : "Chi tiết được phát hiện"}</small><h4>{item.title}</h4><div className="guidance-evidence-explanation"><small>{en ? "Explanation" : "Giải thích"}</small><p>{item.detail}</p></div></div>
      </li>)}</ol>
      </details>
    </section>}
    {steps.length > 0 && <section className="guidance-actions" aria-label={en ? "What you should do" : "Bạn nên làm gì"}>
      <header className="guidance-heading"><span className="guidance-section-number">03</span><div><h3>{en ? "What you should do" : "Bạn nên làm gì?"}</h3><p>{en ? "Follow these steps before replying or making a transaction." : "Các bước xử lý an toàn trước khi phản hồi hoặc giao dịch."}</p></div></header>
      <ol className="guidance-action-list">{steps.map((step, index) => <li key={`${index}-${step}`}><span className="guidance-step-label">{en ? "Step" : "Bước"} {index + 1}</span><p>{step}</p></li>)}</ol>
    </section>}
  </div>;
}
