import { useEffect, useState } from "react";
import { readJsonResponse } from "../../utils/apiResponse";
import "./IncidentsPage.css";

const statuses = { open: "Mới", investigating: "Đang xác minh", resolved: "Đã xử lý", dismissed: "Cảnh báo sai" };
const priorities = { low: "Thấp", medium: "Vừa", high: "Cao", critical: "Khẩn cấp" };

export default function IncidentsPage({ apiBase, token, history, language }) {
  const en = language === "en";
  const [organizations, setOrganizations] = useState([]);
  const [orgId, setOrgId] = useState("");
  const [members, setMembers] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [selected, setSelected] = useState(null);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [orgName, setOrgName] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [scanId, setScanId] = useState("");
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [status, setStatus] = useState("open");
  const [priority, setPriority] = useState("medium");
  const [assignee, setAssignee] = useState("");

  async function request(path, method = "GET", body, signal) {
    const response = await fetch(`${apiBase}${path}`, { method, signal, headers: { Authorization: `Bearer ${token}`, ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
    const data = await readJsonResponse(response);
    if (!response.ok) throw new Error(data.detail || "Không thể tải dữ liệu");
    return data;
  }

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    request("/organizations", "GET", undefined, controller.signal).then(setOrganizations).catch((e) => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, [apiBase, token, revision]);

  useEffect(() => {
    setMembers([]); setIncidents([]); setSelected(null); setEvents([]); setNote("");
    if (!token || !orgId) return;
    const controller = new AbortController();
    Promise.all([request(`/organizations/${orgId}/members`, "GET", undefined, controller.signal), request(`/organizations/${orgId}/incidents`, "GET", undefined, controller.signal)])
      .then(([people, cases]) => { setMembers(people); setIncidents(cases); })
      .catch((e) => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, [orgId, revision, token, apiBase]);

  useEffect(() => {
    setEvents([]);
    if (!selected || !orgId) return;
    const controller = new AbortController();
    setStatus(selected.status); setPriority(selected.priority); setAssignee(String(selected.assignee_id || "")); setNote("");
    request(`/organizations/${orgId}/incidents/${selected.id}/events`, "GET", undefined, controller.signal)
      .then(setEvents).catch((e) => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, [selected?.id, orgId, token]);

  async function act(callback) {
    setError(""); setBusy(true);
    try { await callback(); setRevision((value) => value + 1); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  if (!token) return <section className="incident-workspace"><h2>{en ? "SME incident management" : "Quản lý sự cố doanh nghiệp"}</h2><p>{en ? "Sign in to create a shared workspace." : "Đăng nhập để tạo không gian doanh nghiệp và xử lý sự cố cùng đồng nghiệp."}</p></section>;
  const owner = organizations.find((row) => String(row.id) === orgId)?.role === "owner";
  return <div className="incident-workspace">
    <header><h2>{en ? "SME incident management" : "Quản lý sự cố doanh nghiệp"}</h2><p>{en ? "Share a selected scan with your team, assign an owner and record the verification outcome." : "Chia sẻ một kết quả kiểm tra với nhóm, phân công người xử lý và lưu kết quả xác minh."}</p></header>
    {error && <p className="incident-error" role="alert">{error}</p>}
    <section className="incident-card"><h3>{en ? "Workspace" : "Không gian doanh nghiệp"}</h3>
      <select aria-label="Doanh nghiệp" value={orgId} onChange={(e) => { setOrgId(e.target.value); setError(""); }}><option value="">Chọn doanh nghiệp</option>{organizations.map((row) => <option value={row.id} key={row.id}>{row.name}</option>)}</select>
      <form onSubmit={(e) => { e.preventDefault(); act(async () => { const row = await request("/organizations", "POST", { name: orgName.trim() }); setOrgName(""); setOrgId(String(row.id)); }); }}>
        <input aria-label="Tên doanh nghiệp mới" maxLength={160} placeholder="Tên doanh nghiệp mới" value={orgName} onChange={(e) => setOrgName(e.target.value)} required /><button disabled={busy || !orgName.trim()}>Tạo không gian</button>
      </form>
      {owner && <form onSubmit={(e) => { e.preventDefault(); act(async () => { await request(`/organizations/${orgId}/members`, "POST", { email: memberEmail }); setMemberEmail(""); }); }}><input aria-label="Email thành viên" type="email" placeholder="Email tài khoản thành viên" value={memberEmail} onChange={(e) => setMemberEmail(e.target.value)} required /><button disabled={busy}>Thêm thành viên</button></form>}
      {members.length > 0 && <p>{members.map((person) => person.name).join(" · ")}</p>}
    </section>
    {orgId && <>
      <section className="incident-card"><h3>Tạo sự cố từ kết quả của bạn</h3><p>Khi tạo, bằng chứng của lượt kiểm tra được chia sẻ với thành viên doanh nghiệp này.</p>
        <form onSubmit={(e) => { e.preventDefault(); act(async () => { await request(`/organizations/${orgId}/incidents`, "POST", { scan_id: Number(scanId), title, priority }); setTitle(""); setScanId(""); }); }}>
          <select aria-label="Lượt kiểm tra" value={scanId} onChange={(e) => setScanId(e.target.value)} required><option value="">Chọn lượt kiểm tra đã lưu</option>{history.map((row) => <option key={row.id} value={row.scan_id || row.id}>{row.original_filename || "Nội dung kiểm tra"} · {row.risk_score}/100</option>)}</select>
          <input aria-label="Tiêu đề sự cố" placeholder="Tiêu đề sự cố" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} required />
          <select aria-label="Ưu tiên sự cố mới" value={priority} onChange={(e) => setPriority(e.target.value)}>{Object.entries(priorities).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>
          <button disabled={busy || !title.trim() || !scanId}>Tạo sự cố</button>
        </form>
      </section>
      <div className="incident-counts">{Object.entries(statuses).map(([key, label]) => <span key={key}>{label}: <strong>{incidents.filter((row) => row.status === key).length}</strong></span>)}</div>
      <div className="incident-columns"><section className="incident-card"><h3>Sự cố gần đây</h3>{!incidents.length && <p>Chưa có sự cố.</p>}{incidents.map((row) => <button className={`incident-list-item ${selected?.id === row.id ? "selected" : ""}`} key={row.id} onClick={() => setSelected(row)}><strong>{row.title}</strong><span>{statuses[row.status]} · {priorities[row.priority]} · {row.risk_score}/100</span></button>)}</section>
        {selected && <section className="incident-card"><h3>{selected.title}</h3><p className="incident-evidence">{selected.evidence?.explanation}</p><p>{selected.evidence?.suggested_action}</p>
          {selected.evidence?.timeline?.map((item, index) => <blockquote key={index}>{item.start}–{item.end}s · {item.title}<p>{item.quote}</p></blockquote>)}
          <form onSubmit={(e) => { e.preventDefault(); act(() => request(`/organizations/${orgId}/incidents/${selected.id}`, "PATCH", { status, priority, assignee_id: assignee ? Number(assignee) : null, note })); }}>
            <select aria-label="Trạng thái" value={status} onChange={(e) => setStatus(e.target.value)}>{Object.entries(statuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>
            <select aria-label="Mức ưu tiên" value={priority} onChange={(e) => setPriority(e.target.value)}>{Object.entries(priorities).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>
            <select aria-label="Người xử lý" value={assignee} onChange={(e) => setAssignee(e.target.value)}><option value="">Chưa phân công</option>{members.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}</select>
            <textarea aria-label="Kết quả xác minh" placeholder="Ghi chú và kết quả xác minh (bắt buộc khi đóng sự cố)" maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} required={["resolved", "dismissed"].includes(status)} />
            <button disabled={busy}>Lưu cập nhật</button>
          </form><h4>Nhật ký xử lý</h4>{events.map((event) => <p className="incident-event" key={event.id}>{members.find((person) => person.id === event.user_id)?.name || `#${event.user_id}`} · {event.created_at}<br />{event.note || event.action}</p>)}
        </section>}
      </div>
    </>}
  </div>;
}
