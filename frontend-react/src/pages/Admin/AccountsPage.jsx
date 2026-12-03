import { useEffect, useState } from "react";
import { API_BASE } from "../../hooks/useAppController";
import { readJsonResponse } from "../../utils/apiResponse";
import "./AccountsPage.css";

export default function AccountsPage({ token, currentUser, language }) {
  const en = language === "en";
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("all");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [result, setResult] = useState({ items: [], total: 0, page_size: 20 });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState(null);
  const [draft, setDraft] = useState({ kind: "personal", is_active: true });
  const kindLabel = (value) => ({ personal: en ? "Personal user" : "Người dùng cá nhân", sme: en ? "SME business" : "Doanh nghiệp SME", admin: en ? "Administrator" : "Quản trị viên" })[value];

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    const timer = setTimeout(async () => {
      try {
        const query = new URLSearchParams({ q: search, kind, status, page: String(page) });
        const response = await fetch(`${API_BASE}/admin/accounts?${query}`, { headers: { Authorization: `Bearer ${token}` }, signal: controller.signal });
        const data = await readJsonResponse(response);
        if (response.status === 404) throw new Error(en ? "The backend has not loaded the account API. Restart the backend, then press Refresh." : "Backend chưa nạp API quản lý tài khoản. Khởi động lại backend, sau đó bấm Làm mới.");
        if (!response.ok) throw new Error(data.detail || (en ? "Cannot load accounts." : "Không tải được danh sách tài khoản."));
        if (!controller.signal.aborted) {
          const lastPage = Math.max(1, Math.ceil(data.total / data.page_size));
          if (page > lastPage) setPage(lastPage);
          else setResult(data);
        }
      } catch (err) {
        if (!controller.signal.aborted) { setError(err.message); setResult({ items: [], total: 0, page_size: 20 }); }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [token, search, kind, status, page, refresh, en]);

  function filter(setter, value) {
    setter(value);
    setPage(1);
    setEditing(null);
    setNotice("");
  }

  async function save(event) {
    event.preventDefault();
    if (saving || !editing) return;
    const previousKind = editing.role === "admin" ? "admin" : editing.account_type;
    if (previousKind !== draft.kind || editing.is_active !== draft.is_active) {
      const message = en ? `Update permissions for ${editing.email} to ${kindLabel(draft.kind)} (${draft.is_active ? "active" : "locked"})?` : `Đổi quyền của ${editing.email} thành ${kindLabel(draft.kind)} (${draft.is_active ? "hoạt động" : "bị khóa"})?`;
      if (!window.confirm(message)) return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_BASE}/admin/accounts/${editing.id}`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ role: draft.kind === "admin" ? "admin" : "user", account_type: draft.kind === "personal" ? "personal" : "sme", is_active: draft.is_active }),
      });
      const data = await readJsonResponse(response);
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : (en ? "Cannot update account." : "Không cập nhật được tài khoản."));
      setEditing(null);
      setNotice(en ? `Updated ${data.email}.` : `Đã cập nhật tài khoản ${data.email}.`);
      setRefresh((value) => value + 1);
    } catch (err) { setError(err.message); }
    finally { setSaving(false); }
  }

  async function deleteAccount(user) {
    if (saving || user.role === "admin") return;
    const message = en
      ? `Permanently delete ${user.email}? Their account, scan history and uploaded training records will be deleted. This cannot be undone.`
      : `Xóa vĩnh viễn tài khoản ${user.email}? Tài khoản, lịch sử kiểm tra và bản ghi dữ liệu huấn luyện do tài khoản tải lên sẽ bị xóa. Không thể hoàn tác.`;
    if (!window.confirm(message)) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_BASE}/admin/accounts/${user.id}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await readJsonResponse(response);
      if (!response.ok) throw new Error(data.detail || (en ? "Cannot delete account." : "Không xóa được tài khoản."));
      if (editing?.id === user.id) setEditing(null);
      setNotice(en ? `Deleted ${data.email}.` : `Đã xóa tài khoản ${data.email}.`);
      setRefresh((value) => value + 1);
    } catch (err) { setError(err.message); }
    finally { setSaving(false); }
  }

  const pageCount = Math.max(1, Math.ceil(result.total / result.page_size));
  return <section className="panel admin-accounts-page">
    <div className="admin-evaluation-heading"><div className="admin-section-intro"><h3>{en ? "Users, SMEs and permissions" : "Người dùng, SME và phân quyền"}</h3><p>{en ? "Manage account types, system access and account status." : "Quản lý loại tài khoản, phân quyền truy cập và trạng thái hoạt động."}</p></div><button type="button" className="admin-refresh-button" disabled={loading || saving} onClick={() => setRefresh((value) => value + 1)}>{en ? "Refresh" : "Làm mới"}</button></div>
    <div className="accounts-permission-guide">
      <article><strong>{kindLabel("personal")}</strong><p>{en ? "Run checks and manage personal scan history." : "Kiểm tra lừa đảo và quản lý lịch sử cá nhân."}</p></article>
      <article><strong>{kindLabel("sme")}</strong><p>{en ? "Personal features plus business email checks and team incidents. Team access follows organization membership." : "Thêm kiểm tra email doanh nghiệp và xử lý sự cố SME. Quyền trong từng nhóm theo thành viên doanh nghiệp."}</p></article>
      <article><strong>{kindLabel("admin")}</strong><p>{en ? "System administration, account permissions, training data and audit logs." : "Quản trị hệ thống, phân quyền tài khoản, dữ liệu huấn luyện và nhật ký."}</p></article>
    </div>
    <fieldset className="accounts-filters" disabled={saving}>
      <label><span>{en ? "Search accounts" : "Tìm tài khoản"}</span><input type="search" placeholder={en ? "Name or email…" : "Tên hoặc email…"} value={search} onChange={(event) => filter(setSearch, event.target.value)} /></label>
      <label><span>{en ? "Account type" : "Loại tài khoản"}</span><select aria-label={en ? "Account type" : "Loại tài khoản"} value={kind} onChange={(event) => filter(setKind, event.target.value)}><option value="all">{en ? "All types" : "Tất cả loại tài khoản"}</option>{["personal", "sme", "admin"].map((value) => <option value={value} key={value}>{kindLabel(value)}</option>)}</select></label>
      <label><span>{en ? "Status" : "Trạng thái"}</span><select aria-label={en ? "Status" : "Trạng thái"} value={status} onChange={(event) => filter(setStatus, event.target.value)}><option value="all">{en ? "All statuses" : "Tất cả trạng thái"}</option><option value="active">{en ? "Active" : "Hoạt động"}</option><option value="locked">{en ? "Locked" : "Bị khóa"}</option></select></label>
    </fieldset>
    {error && <p className="accounts-error" role="alert">{error}</p>}
    {notice && <p className="accounts-notice" role="status">{notice}</p>}
    {editing && <form className="accounts-editor" onSubmit={save}>
      <h4>{en ? "Edit account permissions" : "Chỉnh sửa quyền tài khoản"}</h4><p>{editing.full_name || editing.email} · {editing.email}</p>
      <fieldset disabled={saving}>
        <label><span>{en ? "Permission group" : "Nhóm quyền"}</span><select aria-label={en ? "Permission group" : "Nhóm quyền"} value={draft.kind} onChange={(event) => setDraft({ ...draft, kind: event.target.value })}>{["personal", "sme", "admin"].map((value) => <option value={value} key={value}>{kindLabel(value)}</option>)}</select></label>
        <label className="check-row"><input type="checkbox" checked={draft.is_active} onChange={(event) => setDraft({ ...draft, is_active: event.target.checked })} />{en ? "Account active (uncheck to lock)" : "Tài khoản hoạt động (bỏ chọn để khóa)"}</label>
        {draft.kind === "admin" && <p>{en ? "Administrators can change other users' permissions and access system administration." : "Admin có thể thay đổi quyền của người dùng khác và truy cập khu vực quản trị hệ thống."}</p>}
        <div className="accounts-editor-actions"><button type="submit">{saving ? (en ? "Saving…" : "Đang lưu…") : (en ? "Save changes" : "Lưu thay đổi")}</button><button type="button" onClick={() => setEditing(null)}>{en ? "Cancel" : "Hủy"}</button></div>
      </fieldset>
    </form>}
    <div className="admin-records" aria-busy={loading}><div className="admin-records-scroll"><table><thead><tr><th>{en ? "Account" : "Tài khoản"}</th><th>{en ? "Permission group" : "Nhóm quyền"}</th><th>{en ? "Status" : "Trạng thái"}</th><th>{en ? "Created" : "Ngày tạo"}</th><th>{en ? "Actions" : "Thao tác"}</th></tr></thead><tbody>
      {loading ? <tr><td colSpan={5} className="admin-records-empty">{en ? "Loading accounts…" : "Đang tải tài khoản…"}</td></tr> : result.items.length ? result.items.map((user) => <tr key={user.id}>
        <td><strong>{user.full_name || "—"}</strong><span className="admin-cell-note">{user.email}</span><small>#{user.id}{user.id === currentUser.id ? (en ? " · Your account" : " · Tài khoản của bạn") : ""}</small></td>
        <td>{kindLabel(user.role === "admin" ? "admin" : user.account_type)}</td><td><span className={`admin-state${user.is_active ? " positive" : ""}`}>{user.is_active ? (en ? "Active" : "Hoạt động") : (en ? "Locked" : "Bị khóa")}</span></td>
        <td>{user.created_at ? new Date(user.created_at).toLocaleDateString(en ? "en-US" : "vi-VN") : "—"}</td>
        <td><div className="accounts-row-actions"><button type="button" disabled={saving || user.id === currentUser.id} onClick={() => { setEditing(user); setDraft({ kind: user.role === "admin" ? "admin" : user.account_type, is_active: user.is_active }); setNotice(""); setError(""); }}>{en ? "Edit permissions" : "Sửa quyền / Khóa"}</button>{user.role !== "admin" && <button type="button" className="accounts-delete-button" disabled={saving} aria-label={en ? `Delete account ${user.email}` : `Xóa tài khoản ${user.email}`} onClick={() => deleteAccount(user)}>{en ? "Delete account" : "Xóa tài khoản"}</button>}</div></td>
      </tr>) : <tr><td colSpan={5} className="admin-records-empty">{error ? (en ? "Account data could not be loaded." : "Chưa tải được dữ liệu tài khoản.") : (en ? "No matching accounts." : "Không có tài khoản phù hợp.")}</td></tr>}
    </tbody></table></div></div>
    <footer className="registry-pagination"><span>{result.total} {en ? "accounts" : "tài khoản"} · {en ? "Page" : "Trang"} {page}/{pageCount}</span><div><button type="button" disabled={page <= 1 || loading || saving} onClick={() => { setPage(page - 1); setEditing(null); }}>{en ? "Previous" : "Trước"}</button><button type="button" disabled={page >= pageCount || loading || saving} onClick={() => { setPage(page + 1); setEditing(null); }}>{en ? "Next" : "Sau"}</button></div></footer>
    <p className="accounts-self-note">{en ? "Manage your own profile in Profile. You cannot lock or remove your own administrator access here. Changes to roles and account status apply to existing sessions." : "Thông tin cá nhân của bạn được quản lý tại trang Cá nhân. Không thể tự khóa hoặc thu hồi quyền Admin đang sử dụng. Thay đổi quyền và trạng thái áp dụng cho cả phiên đã đăng nhập."}</p>
  </section>;
}
