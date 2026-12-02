import { browserStorage } from "../utils/browserStorage";
import { useEffect, useMemo, useRef, useState } from "react";
import { readJsonResponse } from "../utils/apiResponse";
import { createScanRequestGate } from "../utils/scanRequestGate";
import { runMediaJob } from "../utils/mediaJobs";

export const API_BASE = import.meta.env.VITE_API_BASE || (import.meta.env.DEV && typeof window !== "undefined" && ["localhost", "127.0.0.1"].includes(window.location.hostname) ? "http://localhost:8000" : "");

const GUEST_HISTORY_KEY = "scam_detector_guest_history";
const GUEST_NAME_KEY = "scam_detector_guest_name";
const GUEST_AVATAR_KEY = "scam_detector_guest_avatar";
const GUEST_SINCE_KEY = "scam_detector_guest_since";
const DEVICE_ID_KEY = "scam_detector_device_id";

function loadGuestHistory() {
  try {
    const value = JSON.parse(browserStorage.getItem(GUEST_HISTORY_KEY) || "[]");
    return Array.isArray(value) ? value.filter((item) => item && typeof item === "object" && !Array.isArray(item)) : [];
  } catch {
    return [];
  }
}

function saveGuestHistory(items) {
  if (!browserStorage.setItem(GUEST_HISTORY_KEY, JSON.stringify(items))) {
    alert("Không lưu được lịch sử lâu dài trên trình duyệt. Kết quả hiện chỉ được giữ trong phiên này.");
  }
  return items;
}

function createGuestUser() {
  let createdAt = browserStorage.getItem(GUEST_SINCE_KEY);
  if (!createdAt) {
    createdAt = new Date().toISOString();
    browserStorage.setItem(GUEST_SINCE_KEY, createdAt);
  }
  return {
    id: "guest-device",
    email: "Không yêu cầu email",
    full_name: browserStorage.getItem(GUEST_NAME_KEY) || "Người dùng khách",
    avatar_url: browserStorage.getItem(GUEST_AVATAR_KEY) || null,
    role: "guest",
    account_type: "guest",
    is_active: true,
    created_at: createdAt,
    auth_provider: "local_device",
  };
}

function getDeviceId() {
  let value = browserStorage.getItem(DEVICE_ID_KEY);
  if (!value) {
    value = globalThis.crypto?.randomUUID?.() || `device-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    browserStorage.setItem(DEVICE_ID_KEY, value);
  }
  return value;
}

function browserLabel() {
  const agent = navigator.userAgent;
  if (/Edg\//.test(agent)) return "Microsoft Edge";
  if (/Chrome\//.test(agent)) return "Google Chrome";
  if (/Firefox\//.test(agent)) return "Mozilla Firefox";
  if (/Safari\//.test(agent)) return "Safari";
  return "Trình duyệt khác";
}

async function detectDeviceInfo() {
  const agent = navigator.userAgent || "";
  const touchPoints = navigator.maxTouchPoints || 0;
  const isIPad = /iPad/.test(agent) || (/Macintosh/.test(agent) && touchPoints > 1);
  const isTablet = isIPad || /Tablet|Android(?!.*Mobile)/i.test(agent);
  const isPhone = !isTablet && /Mobi|Android|iPhone|iPod/i.test(agent);
  const deviceType = isTablet ? "Máy tính bảng" : isPhone ? "Điện thoại" : "Máy tính";
  let operatingSystem = "Hệ điều hành chưa rõ";
  if (/Windows NT/i.test(agent)) operatingSystem = "Windows";
  else if (/Android/i.test(agent)) operatingSystem = "Android";
  else if (/iPhone|iPod/i.test(agent)) operatingSystem = "iOS";
  else if (isIPad) operatingSystem = "iPadOS";
  else if (/Mac OS X|Macintosh/i.test(agent)) operatingSystem = "macOS";
  else if (/CrOS/i.test(agent)) operatingSystem = "ChromeOS";
  else if (/Linux/i.test(agent)) operatingSystem = "Linux";

  let model = "";
  if (navigator.userAgentData?.getHighEntropyValues) {
    try {
      const hints = await navigator.userAgentData.getHighEntropyValues(["model", "platform", "platformVersion"]);
      model = String(hints.model || "").trim();
      if (hints.platform) operatingSystem = hints.platform;
    } catch {
      // Browsers may intentionally withhold high-entropy device details.
    }
  }
  if (!model && /Android/i.test(agent)) {
    const androidModel = agent.match(/Android[^;]*;\s*([^;)]+?)(?:\s+Build\/|;|\))/i)?.[1];
    model = String(androidModel || "").replace(/^wv$/i, "").trim();
  }
  const browser = browserLabel();
  return {
    device_name: model ? `${model} · ${deviceType}` : `${deviceType} ${operatingSystem}`,
    platform: operatingSystem,
    browser,
  };
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 90000) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    window.clearTimeout(timer);
  }
}

export default function useAppController() {
  const [token, setToken] = useState(browserStorage.getItem("token") || "");
  const tokenRef = useRef(token);
  tokenRef.current = token;
  const [me, setMe] = useState(() => createGuestUser());
  const [form, setForm] = useState({ email: "", password: "", full_name: "", account_type: "personal" });
  const [authMode, setAuthMode] = useState("login");
  const [scanMode, setScanModeState] = useState("image");
  const [file, setFile] = useState(null);
  const scanRequests = useRef(null);
  if (!scanRequests.current) scanRequests.current = createScanRequestGate();
  const [imagePreview, setImagePreview] = useState("");
  const [textInput, setTextInput] = useState("");
  const [urlInput, setUrlInput] = useState("");
  const [documentFile, setDocumentFile] = useState(null);
  const [mediaFile, setMediaFile] = useState(null);
  const [mediaStatus, setMediaStatus] = useState(null);
  const [isCameraOpen, setIsCameraOpen] = useState(false);
  const [cameraStream, setCameraStream] = useState(null);
  const [cameraError, setCameraError] = useState("");
  const videoRef = useRef(null);
  const [selectedCategoryId, setSelectedCategoryId] = useState("");
  const [categories, setCategories] = useState([]);
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState(() => loadGuestHistory());
  const [selectedHistory, setSelectedHistory] = useState(null);
  const [datasets, setDatasets] = useState([]);
  const [models, setModels] = useState([]);
  const [evaluations, setEvaluations] = useState([]);
  const [evaluationRun, setEvaluationRun] = useState(null);
  const [evaluationRunning, setEvaluationRunning] = useState(false);
  const [backendStatus, setBackendStatus] = useState({ state: "checking", checkedAt: null });
  const [logs, setLogs] = useState([]);
  const [keywords, setKeywords] = useState([]);
  const [feedback, setFeedback] = useState([]);
  const [devices, setDevices] = useState([]);
  const [keywordForm, setKeywordForm] = useState({ keyword: "", category: "phishing", weight: "10" });
  const [datasetForm, setDatasetForm] = useState({
    image_url: "",
    scam_category_id: "",
    is_anonymized: false,
    is_verified: false,
  });
  const [modelForm, setModelForm] = useState({
    version_name: "",
    description: "",
    is_active: false,
  });
  const [evaluationForm, setEvaluationForm] = useState({
    ai_model_id: "",
    macro_f1: "",
    recall: "",
    false_alarm_rate: "",
    explanation_usefulness: "",
  });
  const [logForm, setLogForm] = useState({ action_type: "", description: "" });
  const [loading, setLoading] = useState(false);
  const [authError, setAuthError] = useState("");
  const [activePage, setActivePage] = useState(
    window.location.hash.replace("#", "") || "overview",
  );

  const authHeaders = useMemo(
    () => ({
      Authorization: token ? `Bearer ${token}` : "",
      "Content-Type": "application/json",
    }),
    [token],
  );

  useEffect(() => {
    const syncPage = () => setActivePage(window.location.hash.replace("#", "") || "overview");
    window.addEventListener("hashchange", syncPage);
    return () => window.removeEventListener("hashchange", syncPage);
  }, []);

  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" });
  }, [activePage]);

  async function refreshBackendStatus() {
    try {
      const response = await fetchWithTimeout(`${API_BASE}/health`, { cache: "no-store" }, 15000);
      if (!response.ok) throw new Error("health check failed");
      const data = await response.json();
      setBackendStatus({ ...data, state: data.status === "ok" ? "online" : "degraded", checkedAt: new Date().toISOString() });
      return true;
    } catch {
      const remoteHost = !["localhost", "127.0.0.1"].includes(window.location.hostname);
      setBackendStatus((current) => ({ ...current, state: remoteHost ? "waking" : "offline", checkedAt: new Date().toISOString() }));
      return false;
    }
  }

  useEffect(() => {
    refreshBackendStatus();
    const timer = window.setInterval(refreshBackendStatus, 30000);
    const refreshWhenVisible = () => {
      if (document.visibilityState === "visible") refreshBackendStatus();
    };
    window.addEventListener("focus", refreshBackendStatus);
    document.addEventListener("visibilitychange", refreshWhenVisible);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshBackendStatus);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
    };
  }, []);

  useEffect(() => {
    const send = (basePayload, location = {}) => fetch(`${API_BASE}/device-heartbeat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...basePayload, ...location }),
    }).catch(() => {});

    async function locateByIp(basePayload) {
      try {
        const response = await fetch("https://ipwho.is/", { cache: "no-store" });
        const data = await response.json();
        if (!response.ok || data.success === false || !Number.isFinite(data.latitude) || !Number.isFinite(data.longitude)) {
          throw new Error("ip_location_unavailable");
        }
        const location = {
          latitude: data.latitude,
          longitude: data.longitude,
          location_accuracy: 25000,
          location_permission: "ip",
        };
        await send(basePayload, location);
      } catch {
        await send(basePayload, { location_permission: "unavailable" });
      }
    }
    detectDeviceInfo().then((device) => locateByIp({ device_id: getDeviceId(), ...device }));
  }, []);

  function invalidatePendingScan() {
    setMediaStatus(null);
    scanRequests.current.invalidate();
    setLoading(false);
  }

  function setScanMode(mode) {
    invalidatePendingScan();
    setScanModeState(mode);
    setResult(null);
  }

  function updateTextInput(value) {
    invalidatePendingScan();
    setTextInput(value);
    setResult(null);
  }

  function updateUrlInput(value) {
    invalidatePendingScan();
    setUrlInput(value);
    setResult(null);
  }

  useEffect(() => {
    if (!token) {
      setMe(createGuestUser());
      setHistory(loadGuestHistory());
      return;
    }
    let active = true;
    fetchWithTimeout(`${API_BASE}/me`, { headers: authHeaders }, 15000)
      .then(async (res) => {
        if (res.status === 401 || res.status === 403) return null;
        if (!res.ok) throw new Error("Account server unavailable");
        return readJsonResponse(res);
      })
      .then((data) => {
        if (!active) return;
        if (data?.id) {
          setMe(data);
          return;
        }
        browserStorage.removeItem("token");
        setToken("");
        setMe(createGuestUser());
        setHistory(loadGuestHistory());
      })
      .catch(() => {
        // A temporary network/server failure must not erase a valid session.
      });
    return () => { active = false; };
  }, [token, authHeaders, backendStatus.state]);

  useEffect(() => {
    fetchCategories();
    fetchModels();
    if (token && me?.role !== "guest") {
      fetchHistory();
    }
    if (token && me?.role === "admin") {
      fetchDatasets();
      fetchEvaluations();
      fetchLogs();
      fetchKeywords();
      fetchFeedback();
      fetchDevices();
    } else if (!token) {
      setHistory(loadGuestHistory());
    }
  }, [token, me?.role, backendStatus.state === "online"]);

  useEffect(() => {
    if (!token || me?.role !== "admin") return undefined;
    if (activePage === "admin-feedback") fetchFeedback();
    if (activePage === "admin-devices") fetchDevices();
    if (!['admin-feedback', 'admin-devices'].includes(activePage)) return undefined;
    const refresh = window.setInterval(() => {
      if (activePage === "admin-feedback") fetchFeedback();
      if (activePage === "admin-devices") fetchDevices();
    }, 30000);
    return () => window.clearInterval(refresh);
  }, [activePage, token, me?.role]);

  useEffect(() => {
    return () => { if (imagePreview.startsWith("blob:")) URL.revokeObjectURL(imagePreview); };
  }, [imagePreview]);

  useEffect(() => {
    if (videoRef.current && cameraStream)
      videoRef.current.srcObject = cameraStream;
  }, [cameraStream]);

  useEffect(() => {
    return () => cameraStream?.getTracks().forEach((track) => track.stop());
  }, [cameraStream]);

  async function fetchList(path, apply) {
    const requestToken = token;
    try {
      const res = await fetchWithTimeout(`${API_BASE}${path}`, { headers: authHeaders }, 15000);
      if (!res.ok) return;
      const data = await readJsonResponse(res);
      if (tokenRef.current === requestToken && Array.isArray(data)) apply(data);
    } catch {
      // The health monitor retries after a connection failure. Keep current data.
    }
  }

  function fetchCategories() {
    return fetchList("/scam-categories", (data) => {
      setCategories(data);
      if (data.length && !selectedCategoryId) setSelectedCategoryId(String(data[0].id));
    });
  }

  function fetchHistory() {
    if (!token || me?.role === "guest") {
      setHistory(loadGuestHistory());
      return;
    }
    return fetchList("/scan-history", setHistory);
  }

  function fetchDatasets() { return fetchList("/training-dataset", setDatasets); }
  function fetchModels() { return fetchList("/ai-models", setModels); }
  function fetchEvaluations() { return fetchList("/model-evaluations", setEvaluations); }
  function fetchLogs() { return fetchList("/system-logs", setLogs); }
  function fetchKeywords() { return fetchList("/scam-keywords", setKeywords); }
  function fetchFeedback() { return fetchList("/scan-feedback", setFeedback); }
  function fetchDevices() { return fetchList("/admin/devices", setDevices); }

  function withRequestErrors(handler) {
    return async (...args) => {
      try { await handler(...args); }
      catch (error) { alert(error.message || "Không kết nối được máy chủ. Vui lòng thử lại."); }
    };
  }

  function completeAuth(data) {
    invalidatePendingScan();
    setResult(null);
    setSelectedHistory(null);
    setHistory([]);
    browserStorage.setItem("token", data.token);
    setToken(data.token);
    setMe(data.user);
    if (data.user?.role !== "admin" && data.user?.account_type !== "sme") {
      setScanMode((prev) => (prev === "email" ? "image" : prev));
    }
    setForm({ email: "", password: "", full_name: "", account_type: "personal" });
    setAuthError("");
    navigate("overview");
  }

  async function handleAuth(event) {
    event.preventDefault();
    setLoading(true);
    setAuthError("");
    try {
      const adminMode = activePage === "admin-login";
      const endpoint = adminMode ? "/admin/login" : authMode === "register" ? "/register" : "/login";
      const payload = { email: form.email, password: form.password };
      if (authMode === "register" && !adminMode) {
        payload.full_name = form.full_name;
        payload.account_type = form.account_type === "sme" ? "sme" : "personal";
      }
      const res = await fetch(`${API_BASE}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await readJsonResponse(res);
      if (!res.ok) {
        setAuthError(data.detail || "Không thể xác thực tài khoản");
        return;
      }
      completeAuth(data);
    } catch (error) {
      setAuthError(error.message || "Không kết nối được máy chủ. Hãy kiểm tra backend.");
    } finally {
      setLoading(false);
    }
  }

  async function updateProfile(fullName, avatarUrl, accountType) {
    if (!token || me?.role === "guest") {
      const normalized = fullName.trim().replace(/\s+/g, " ");
      browserStorage.setItem(GUEST_NAME_KEY, normalized);
      if (avatarUrl) {
        if (!browserStorage.setItem(GUEST_AVATAR_KEY, avatarUrl)) throw new Error("Không lưu được ảnh đại diện trên trình duyệt.");
      } else {
        browserStorage.removeItem(GUEST_AVATAR_KEY);
      }
      const guest = { ...createGuestUser(), full_name: normalized, avatar_url: avatarUrl || null };
      setMe(guest);
      return guest;
    }
    const updateBody = { full_name: fullName, avatar_url: avatarUrl };
    if (accountType === "personal" || accountType === "sme") {
      updateBody.account_type = accountType;
    }
    const res = await fetch(`${API_BASE}/me`, {
      method: "PATCH",
      headers: authHeaders,
      body: JSON.stringify(updateBody),
    });
    const data = await readJsonResponse(res);
    if (!res.ok) {
      throw new Error(data.detail || "Không thể cập nhật hồ sơ");
    }
    setMe(data);
    if (data?.role !== "admin" && data?.account_type !== "sme") {
      setScanMode((prev) => (prev === "email" ? "image" : prev));
    }
    return data;
  }

  async function changePassword(currentPassword, newPassword) {
    const res = await fetchWithTimeout(`${API_BASE}/me/password`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }, 15000);
    const data = await readJsonResponse(res);
    if (!res.ok) throw new Error(data.detail || "Không thể đổi mật khẩu");
  }

  async function handleScan(event) {
    event.preventDefault();
    if (!file) {
      alert("Vui lòng chọn ảnh trước khi phân tích");
      return;
    }
    const request = scanRequests.current.begin();
    setLoading(true);
    const body = new FormData();
    body.append("file", file);
    if (selectedCategoryId)
      body.append("scam_category_id", String(selectedCategoryId));
    const requestHeaders = token
      ? { Authorization: `Bearer ${token}` }
      : undefined;
    try {
      const res = await fetchWithTimeout(`${API_BASE}/check-image`, {
        method: "POST",
        headers: requestHeaders,
        body,
      });
      const data = await readJsonResponse(res);
      if (!scanRequests.current.isCurrent(request)) return;
      if (!res.ok) {
        alert(data.detail || "Lỗi phân tích ảnh");
        return;
      }
      setBackendStatus((current) => ({ ...current, state: "online", checkedAt: new Date().toISOString() }));
      finalizeAnalysis(data, file.name);
    } catch (error) {
      if (!scanRequests.current.isCurrent(request)) return;
      alert(error.name === "AbortError" ? "Phân tích quá 90 giây. Máy chủ đã dừng chờ; vui lòng thử lại." : "Không kết nối được máy chủ phân tích");
    } finally {
      if (scanRequests.current.isCurrent(request)) setLoading(false);
    }
  }

  function finalizeAnalysis(data, fallbackName) {
    const normalizedResult = {
      ...data,
      id: data.scan_id || Date.now(),
      original_filename: data.original_filename || fallbackName,
      created_at: data.created_at || new Date().toISOString(),
    };
    setResult(normalizedResult);

    if (data.storage === "database" && token) {
      fetchHistory();
      return;
    }

    try {
      const localHistory = loadGuestHistory();
      const updatedLocal = saveGuestHistory([normalizedResult, ...localHistory]);
      setHistory(updatedLocal);
    } catch {
      alert("Trình duyệt đã đầy bộ nhớ lịch sử. Hãy xóa bớt dữ liệu cũ.");
    }
  }

  async function handleContentScan(event) {
    event.preventDefault();
    let endpoint = "";
    let options = { method: "POST" };
    let fallbackName = "Nội dung phân tích";

    if (scanMode === "text") {
      if (!textInput.trim()) {
        alert("Vui lòng dán nội dung tin nhắn cần kiểm tra");
        return;
      }
      endpoint = "/check-text";
      fallbackName = "Nội dung tin nhắn";
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify({ text: textInput.trim() });
    } else if (scanMode === "url") {
      if (!urlInput.trim()) {
        alert("Vui lòng nhập URL cần kiểm tra");
        return;
      }
      endpoint = "/check-url";
      fallbackName = urlInput.trim();
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify({ url: urlInput.trim() });
    } else if (scanMode === "media") {
      if (!mediaFile) { alert("Vui lòng chọn âm thanh hoặc video cần kiểm tra"); return; }
      endpoint = "/check-media";
      fallbackName = mediaFile.name;
      const body = new FormData();
      body.append("file", mediaFile);
      options.body = body;
    } else if (scanMode === "pdf" || scanMode === "email") {
      if (!documentFile) {
        alert("Vui lòng chọn tài liệu cần kiểm tra");
        return;
      }
      endpoint = scanMode === "email" ? "/check-email" : "/check-document";
      fallbackName = documentFile.name;
      const body = new FormData();
      body.append("file", documentFile);
      options.body = body;
    } else {
      return handleScan(event);
    }

    if (token) {
      options.headers = {
        ...(options.headers || {}),
        Authorization: `Bearer ${token}`,
      };
    }

    const request = scanRequests.current.begin();
    setLoading(true);
    try {
      if (scanMode === "media") {
        setMediaStatus({ stage: "Đang gửi file tới máy chủ…", progress: 0 });
        const data = await runMediaJob({
          apiBase: API_BASE, options, request: fetchWithTimeout,
          isCurrent: () => scanRequests.current.isCurrent(request),
          onProgress: (status) => { if (scanRequests.current.isCurrent(request)) setMediaStatus(status); },
        });
        if (data && scanRequests.current.isCurrent(request)) {
          setBackendStatus((current) => ({ ...current, state: "online", checkedAt: new Date().toISOString() }));
          finalizeAnalysis(data, fallbackName);
        }
        return;
      }
      const res = await fetchWithTimeout(`${API_BASE}${endpoint}`, options, scanMode === "media" ? 300000 : 90000);
      const data = await readJsonResponse(res);
      if (!scanRequests.current.isCurrent(request)) return;
      if (!res.ok) {
        if (res.status === 404 && endpoint === "/check-media") {
          alert("Máy chủ đang chạy phiên bản cũ, chưa có kiểm tra âm thanh/video. Hãy khởi động lại chế độ online rồi mở link mới.");
          return;
        }
        alert(data.detail || "Không thể phân tích nội dung");
        return;
      }
      setBackendStatus((current) => ({ ...current, state: "online", checkedAt: new Date().toISOString() }));
      finalizeAnalysis(data, fallbackName);
    } catch (error) {
      if (!scanRequests.current.isCurrent(request)) return;
      alert(error.name === "AbortError" ? "Yêu cầu tải file hoặc lấy tiến trình bị quá thời gian. Kiểm tra đường truyền và tránh gửi lại cùng file liên tục." : error.message || "Không kết nối được máy chủ phân tích");
    } finally {
      if (scanRequests.current.isCurrent(request)) setLoading(false);
    }
  }

  function handleImageSelect(event) {
    invalidatePendingScan();
    const selectedFile = event.target.files[0];
    setFile(selectedFile || null);
    setImagePreview(selectedFile ? URL.createObjectURL(selectedFile) : "");
    setResult(null);
  }

  function handleDocumentSelect(event) {
    invalidatePendingScan();
    const selectedFile = event.target.files[0];
    const email = scanMode === "email";
    if (selectedFile && (selectedFile.size > (email ? 5 : 15) * 1024 * 1024 || !(email ? /\.eml$/i : /\.pdf$/i).test(selectedFile.name))) {
      alert(email ? "Chọn email .eml tối đa 5 MB" : "Chọn PDF tối đa 15 MB");
      event.target.value = "";
      setDocumentFile(null);
      setResult(null);
      return;
    }
    setDocumentFile(selectedFile || null);
    setResult(null);
  }

  function handleMediaSelect(event) {
    invalidatePendingScan();
    const selected = event.target.files[0];
    setResult(null);
    if (selected && (selected.size > 30 * 1024 * 1024 || !/\.(mp3|wav|m4a|mp4|mov|webm|ogg|flac|mkv)$/i.test(selected.name))) {
      alert("Chọn âm thanh/video được hỗ trợ, tối đa 30 MB và 3 phút.");
      event.target.value = "";
      setMediaFile(null);
      return;
    }
    setMediaFile(selected || null);
  }

  async function openCamera() {
    setCameraError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("Trình duyệt này không hỗ trợ mở camera trực tiếp.");
      setIsCameraOpen(true);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false,
      });
      setCameraStream(stream);
      setIsCameraOpen(true);
    } catch {
      setCameraError(
        "Không thể mở camera. Hãy cấp quyền camera cho trình duyệt rồi thử lại.",
      );
      setIsCameraOpen(true);
    }
  }

  function closeCamera() {
    cameraStream?.getTracks().forEach((track) => track.stop());
    setCameraStream(null);
    setIsCameraOpen(false);
    setCameraError("");
  }

  function capturePhoto() {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) {
      setCameraError(
        "Camera chưa sẵn sàng. Vui lòng đợi một chút rồi chụp lại.",
      );
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setCameraError("Không thể tạo ảnh từ camera.");
          return;
        }
        const capturedFile = new File([blob], `camera-${Date.now()}.jpg`, {
          type: "image/jpeg",
        });
        invalidatePendingScan();
        setFile(capturedFile);
        setImagePreview(URL.createObjectURL(capturedFile));
        setResult(null);
        closeCamera();
      },
      "image/jpeg",
      0.92,
    );
  }

  async function handleCreateDataset(event) {
    event.preventDefault();
    if (!datasetForm.image_url) {
      alert("Vui lòng nhập image_url");
      return;
    }
    const res = await fetch(`${API_BASE}/training-dataset`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        ...datasetForm,
        scam_category_id: Number(datasetForm.scam_category_id || 0) || null,
      }),
    });
    const data = await readJsonResponse(res);
    if (!res.ok) {
      alert(data.detail || "Không thể tạo dataset");
      return;
    }
    setDatasetForm({
      image_url: "",
      scam_category_id: "",
      is_anonymized: false,
      is_verified: false,
    });
    fetchDatasets();
  }

  async function handleCreateModel(event) {
    event.preventDefault();
    if (!modelForm.version_name) {
      alert("Vui lòng nhập tên phiên bản model");
      return;
    }
    const res = await fetch(`${API_BASE}/ai-models`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify(modelForm),
    });
    const data = await readJsonResponse(res);
    if (!res.ok) {
      alert(data.detail || "Không thể tạo model");
      return;
    }
    setModelForm({ version_name: "", description: "", is_active: false });
    fetchModels();
  }

  async function handleCreateEvaluation(event) {
    event.preventDefault();
    const res = await fetch(`${API_BASE}/model-evaluations`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        ai_model_id: Number(evaluationForm.ai_model_id),
        macro_f1: evaluationForm.macro_f1 === "" ? null : Number(evaluationForm.macro_f1),
        recall: evaluationForm.recall === "" ? null : Number(evaluationForm.recall),
        false_alarm_rate: evaluationForm.false_alarm_rate === "" ? null : Number(evaluationForm.false_alarm_rate),
        explanation_usefulness: evaluationForm.explanation_usefulness === "" ? null : Number(evaluationForm.explanation_usefulness),
      }),
    });
    const data = await readJsonResponse(res);
    if (!res.ok) {
      alert(data.detail || "Không thể lưu đánh giá");
      return;
    }
    setEvaluationForm({
      ai_model_id: "",
      macro_f1: "",
      recall: "",
      false_alarm_rate: "",
      explanation_usefulness: "",
    });
    fetchEvaluations();
  }

  async function handleRunEvaluation() {
    setEvaluationRunning(true);
    try {
      const res = await fetchWithTimeout(`${API_BASE}/model-evaluations/run`, {
        method: "POST",
        headers: authHeaders,
      }, 180000);
      const data = await readJsonResponse(res);
      if (!res.ok) {
        alert(data.detail || "Không thể chạy bộ đánh giá tự động");
        return;
      }
      setEvaluationRun(data);
      setBackendStatus({ ...data.runtime, state: "online", checkedAt: new Date().toISOString() });
      fetchEvaluations();
      fetchLogs();
    } catch (error) {
      alert(error.name === "AbortError" ? "Bộ đánh giá chạy quá 3 phút." : "Không kết nối được backend để đánh giá.");
      refreshBackendStatus();
    } finally {
      setEvaluationRunning(false);
    }
  }

  async function handleCreateLog(event) {
    event.preventDefault();
    if (!logForm.action_type) {
      alert("Vui lòng nhập action type");
      return;
    }
    const res = await fetch(`${API_BASE}/system-logs`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify(logForm),
    });
    const data = await readJsonResponse(res);
    if (!res.ok) {
      alert(data.detail || "Không thể ghi log");
      return;
    }
    setLogForm({ action_type: "", description: "" });
    fetchLogs();
  }

  async function handleCreateKeyword(event) {
    event.preventDefault();
    const res = await fetch(`${API_BASE}/scam-keywords`, { method: "POST", headers: authHeaders, body: JSON.stringify({ ...keywordForm, weight: Number(keywordForm.weight) }) });
    const data = await readJsonResponse(res);
    if (!res.ok) { alert(data.detail || "Không thể thêm từ khóa"); return; }
    setKeywordForm({ keyword: "", category: "phishing", weight: "10" });
    fetchKeywords();
  }

  function logout() {
    invalidatePendingScan();
    closeCamera();
    setSelectedHistory(null);
    browserStorage.removeItem("token");
    setToken("");
    setMe(createGuestUser());
    setScanMode((prev) => (prev === "email" ? "image" : prev));
    setResult(null);
    setImagePreview("");
    setHistory(loadGuestHistory());
    setDatasets([]);
    setModels([]);
    setEvaluations([]);
    setLogs([]);
    setFeedback([]);
    setDevices([]);
    navigate("overview");
  }

  function navigate(page) {
    window.location.hash = page;
    setActivePage(page);
  }

  return {
    token,
    me,
    form,
    setForm,
    loading,
    authError,
    authMode,
    setAuthMode,
    handleAuth,
    updateProfile,
    changePassword,
    activePage,
    navigate,
    logout,
    categories,
    scanMode,
    setScanMode,
    selectedCategoryId,
    setSelectedCategoryId,
    file,
    imagePreview,
    result,
    handleScan,
    handleContentScan,
    handleImageSelect,
    textInput,
    setTextInput: updateTextInput,
    urlInput,
    setUrlInput: updateUrlInput,
    documentFile,
    mediaFile,
    mediaStatus,
    handleMediaSelect,
    handleDocumentSelect,
    isCameraOpen,
    cameraStream,
    cameraError,
    videoRef,
    openCamera,
    closeCamera,
    capturePhoto,
    history,
    selectedHistory,
    setSelectedHistory,
    datasets,
    models,
    evaluations,
    evaluationRun,
    evaluationRunning,
    handleRunEvaluation,
    backendStatus,
    refreshBackendStatus,
    logs,
    keywords,
    feedback,
    devices,
    fetchFeedback,
    fetchDevices,
    keywordForm,
    setKeywordForm,
    handleCreateKeyword: withRequestErrors(handleCreateKeyword),
    datasetForm,
    setDatasetForm,
    modelForm,
    setModelForm,
    evaluationForm,
    setEvaluationForm,
    logForm,
    setLogForm,
    handleCreateDataset: withRequestErrors(handleCreateDataset),
    handleCreateModel: withRequestErrors(handleCreateModel),
    handleCreateEvaluation: withRequestErrors(handleCreateEvaluation),
    handleCreateLog: withRequestErrors(handleCreateLog),
  };
}
