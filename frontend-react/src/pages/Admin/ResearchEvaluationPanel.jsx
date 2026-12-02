import { useEffect, useState } from "react";
import { API_BASE } from "../../hooks/useAppController";
import { readJsonResponse } from "../../utils/apiResponse";
import "./ResearchEvaluationPanel.css";

export default function ResearchEvaluationPanel({ token, language, refreshKey }) {
  const en = language === "en";
  const [ratings, setRatings] = useState(null);
  const [reports, setReports] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [file, setFile] = useState(null);
  const [notice, setNotice] = useState("");
  const headers = { Authorization: `Bearer ${token}` };
  async function read(response) {
    const data = await readJsonResponse(response);
    if (response.status === 404) throw new Error(en ? "Restart the backend to load research evaluation APIs." : "Khởi động lại backend để nạp API đánh giá nghiên cứu.");
    if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
    return data;
  }
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    Promise.all([
      fetch(`${API_BASE}/explanation-ratings/summary`, { headers, signal: controller.signal }).then(read),
      fetch(`${API_BASE}/research-evaluations`, { headers, signal: controller.signal }).then(read),
    ]).then(([summary, history]) => { if (!controller.signal.aborted) { setRatings(summary); setReports(history); } })
      .catch((err) => { if (!controller.signal.aborted) setError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [token, refresh, refreshKey, en]);

  async function upload(event) {
    event.preventDefault();
    if (!file || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      if (file.size > 4 * 1024 * 1024) throw new Error(en ? "Maximum file size is 4 MB." : "Tệp tối đa 4 MB.");
      const payload = JSON.parse(await file.text());
      const report = await fetch(`${API_BASE}/research-evaluations`, { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(payload) }).then(read);
      setReports((items) => [report, ...items].slice(0, 20)); setSelectedId(report.id);
      setNotice(en ? "Predictions imported; all metrics were recalculated by the server." : "Đã nhập kết quả dự đoán; các chỉ số được máy chủ tính lại từ từng mẫu.");
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  async function download() {
    if (!selected || busy) return;
    setBusy(true); setError("");
    try {
      const report = await fetch(`${API_BASE}/research-evaluations/${selected.id}`, { headers }).then(read);
      const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
      const link = document.createElement("a"); link.href = url; link.download = `research-evaluation-${selected.id}.json`; document.body.appendChild(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  const selected = reports.find((item) => item.id === selectedId) || reports[0];
  const metrics = selected?.metrics;
  const percent = (value) => value == null ? "—" : `${(Number(value) * 100).toFixed(1)}%`;
  const provenance = { synthetic_fixture: en ? "Synthetic test data" : "Dữ liệu kiểm thử tổng hợp", external_unverified: en ? "External data · unverified" : "Dữ liệu ngoài · chưa xác minh", declared_holdout: en ? "Declared holdout · independence unverified" : "Khai báo tập độc lập · chưa xác minh" };
  return <section className="research-evaluation-panel">
    <div className="research-heading"><div><h3>{en ? "Research evaluation" : "Đánh giá phục vụ nghiên cứu"}</h3><p>{en ? "Measured predictions and voluntary human ratings have separate scopes." : "Kết quả dự đoán và đánh giá của người dùng được trình bày theo phạm vi riêng."}</p></div><button type="button" disabled={busy || loading} onClick={() => setRefresh((value) => value + 1)}>{en ? "Refresh research data" : "Làm mới dữ liệu nghiên cứu"}</button></div>
    {error && <p role="alert" className="research-error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <section className="research-human-ratings" aria-busy={loading}>
      <h4>Explanation Usefulness · {en ? "Human ratings" : "Người dùng đánh giá"}</h4>
      <div className="research-rating-summary"><strong>{ratings?.count ? `${ratings.mean_usefulness_1_to_5.toFixed(2)} / 5` : (en ? "No ratings yet" : "Chưa có đánh giá")}</strong><span>{ratings?.count ?? "—"} {en ? "ratings" : "lượt chấm"} · {ratings?.participants ?? "—"} {en ? "participants" : "người đánh giá"} · {ratings?.scans ?? "—"} {en ? "scans" : "lượt kiểm tra"}</span></div>
      <div className="research-rating-bars">{[1, 2, 3, 4, 5].map((value) => <div key={value}><span>{value}/5</span><progress aria-label={`${en ? "Ratings" : "Lượt chấm"} ${value}/5`} value={ratings?.distribution?.[String(value)] || 0} max={Math.max(1, ratings?.count || 0)} /><b>{ratings?.distribution?.[String(value)] ?? "—"}</b></div>)}</div>
      <p>{en ? "Normalized score" : "Điểm chuẩn hóa"}: {ratings?.count ? percent(ratings.normalized_mean) : "—"} · (mean − 1) / 4.</p>
      <small>{en ? "Voluntary ratings across scans and versions, not a controlled user study. The same user can update their rating on a scan without adding a duplicate vote." : "Điểm tự nguyện trên nhiều lượt kiểm tra/phiên bản, chưa phải nghiên cứu người dùng có kiểm soát. Một người chấm lại cùng lượt kiểm tra sẽ cập nhật phiếu cũ."}</small>
    </section>
    <h4>{en ? "Evaluate a supplied test set" : "Đánh giá trên bộ kiểm tra được cung cấp"}</h4>
    <p>{en ? "Run scripts/run_research_evaluation.py on a labelled test CSV, then import its predictions JSON here. Image/document/media pipelines may supply the same prediction format. The server recalculates metrics; it does not trust supplied aggregate scores." : "Chạy scripts/run_research_evaluation.py với CSV kiểm tra có nhãn, rồi nhập tệp JSON dự đoán tại đây. Pipeline ảnh/tài liệu/media có thể xuất cùng định dạng dự đoán. Máy chủ tự tính chỉ số, không lấy điểm tổng hợp nhập sẵn."}</p>
    <form className="research-upload" onSubmit={upload}><label><span>{en ? "Prediction JSON (up to 4 MB)" : "JSON dự đoán (tối đa 4 MB)"}</span><input type="file" accept=".json,application/json" disabled={busy} onChange={(event) => setFile(event.target.files[0] || null)} /></label><button type="submit" disabled={!file || busy}>{busy ? (en ? "Processing…" : "Đang xử lý…") : (en ? "Import and calculate metrics" : "Nhập và tính chỉ số")}</button></form>
    {!selected && <p>{en ? "No research reports yet. The regression suite below remains available." : "Chưa có báo cáo nghiên cứu. Bộ kiểm thử hồi quy bên dưới vẫn sử dụng được."}</p>}
    {selected && <>
      <label className="research-report-select"><span>{en ? "Saved report" : "Báo cáo đã lưu"}</span><select aria-label={en ? "Saved research report" : "Báo cáo nghiên cứu đã lưu"} value={selected.id} onChange={(event) => setSelectedId(Number(event.target.value))}>{reports.map((report) => <option value={report.id} key={report.id}>#{report.id} · {report.dataset_name} · {report.metrics.samples} {en ? "samples" : "mẫu"}</option>)}</select></label>
      <p><strong>{selected.dataset_name}</strong> · {provenance[selected.provenance]} · {metrics.samples} {en ? "samples" : "mẫu"} · {metrics.label_scheme === "binary" ? (en ? "Binary labels" : "Nhãn nhị phân") : (en ? "Three risk levels" : "Ba mức rủi ro")}</p>
      <p>{en ? "Source" : "Nguồn"}: {selected.source}</p><p>{en ? "Detector version declared by producer" : "Phiên bản bộ phát hiện do bên tạo báo cáo cung cấp"}: {selected.detector_version}</p><code className="research-fingerprint">SHA-256: {selected.dataset_sha256}</code>
      <div className="research-kpis"><article><span>Macro-F1</span><strong>{percent(metrics.macro_f1)}</strong></article><article><span>Recall</span><strong>{percent(metrics.binary.recall)}</strong></article><article><span>False Alarm Rate</span><strong>{percent(metrics.binary.false_alarm_rate)}</strong></article><article><span>{en ? "Samples" : "Số mẫu"}</span><strong>{metrics.samples}</strong></article></div>
      <p>TP {metrics.binary.true_positive} · TN {metrics.binary.true_negative} · FP {metrics.binary.false_positive} · FN {metrics.binary.false_negative}</p>
      <div className="research-table-scroll"><table><caption>{en ? "Confusion matrix: expected rows, predicted columns" : "Ma trận nhầm lẫn: hàng nhãn thật, cột dự đoán"}</caption><thead><tr><th>{en ? "Expected / predicted" : "Thật / Dự đoán"}</th>{metrics.labels.map((label) => <th key={label}>{label}</th>)}</tr></thead><tbody>{metrics.labels.map((label) => <tr key={label}><th>{label}</th>{metrics.labels.map((prediction) => <td key={prediction}>{metrics.confusion_matrix[label][prediction]}</td>)}</tr>)}</tbody></table></div>
      <div className="research-table-scroll"><table><caption>{en ? "Per-class metrics" : "Chỉ số từng lớp"}</caption><thead><tr><th>{en ? "Class" : "Lớp"}</th><th>Precision</th><th>Recall</th><th>F1</th><th>{en ? "Support" : "Số mẫu"}</th></tr></thead><tbody>{Object.entries(metrics.per_class).map(([label, value]) => <tr key={label}><th>{label}</th><td>{percent(value.precision)}</td><td>{percent(value.recall)}</td><td>{percent(value.f1)}</td><td>{value.support}</td></tr>)}</tbody></table></div>
      <p>{en ? "— means an undefined metric (missing a required class or denominator). Test-set independence and labels must be verified separately. Results apply only to these samples. Human ratings at import are a separate snapshot across versions." : "— là chỉ số chưa xác định do thiếu lớp hoặc mẫu số. Cần xác minh độc lập nguồn dữ liệu và nhãn. Kết quả chỉ áp dụng cho các mẫu này. Điểm người dùng tại lúc nhập là ảnh chụp riêng trên nhiều phiên bản."}</p>
      <button type="button" disabled={busy} onClick={download}>{en ? "Export full research report (JSON)" : "Xuất báo cáo nghiên cứu đầy đủ (JSON)"}</button>
    </>}
  </section>;
}
