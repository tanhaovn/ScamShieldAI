import { readJsonResponse } from "./apiResponse.js";

async function jobResponse(response) {
  let data;
  try { data = await readJsonResponse(response); }
  catch (error) {
    if ([502, 504, 520, 522, 524].includes(response.status)) {
      throw new Error(`Đường truyền tới máy chủ bị ngắt hoặc quá thời gian (HTTP ${response.status}).`);
    }
    throw error;
  }
  if (!response.ok) {
    if (response.status === 404) throw new Error("Máy chủ chưa cập nhật luồng xử lý video mới hoặc phiên xử lý đã mất sau khi máy chủ khởi động lại.");
    throw new Error(data.detail || `Yêu cầu thất bại (HTTP ${response.status}).`);
  }
  return data;
}

// Upload once, then use short status requests. A slow CPU transcription must
// not keep a single Cloudflare HTTP connection open until proxy timeout.
export async function runMediaJob({ apiBase, options, request, isCurrent, onProgress = () => {},
  pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms)), now = Date.now, maxWaitMs = 20 * 60 * 1000 }) {
  const started = now();
  onProgress({ stage: "Đang gửi file tới máy chủ…", progress: 0 });
  const accepted = await jobResponse(await request(`${apiBase}/media-jobs`, options, 60000));
  if (!isCurrent()) return null;
  if (!accepted.job_id || !accepted.access_token) throw new Error("Máy chủ chưa trả về mã xử lý video hợp lệ.");
  let failures = 0;
  while (isCurrent()) {
    if (now() - started > maxWaitMs) throw new Error("Máy chủ vẫn xử lý quá lâu. Kết quả tài khoản sẽ được lưu vào Lịch sử khi hoàn tất; tránh tải lại cùng file liên tục.");
    let response;
    try {
      response = await request(`${apiBase}/media-jobs/${encodeURIComponent(accepted.job_id)}`, {
        headers: { ...(options.headers || {}), "X-Scan-Token": accepted.access_token }, cache: "no-store",
      }, 15000);
      if ([502, 503, 504, 520, 522, 524].includes(response.status)) throw new Error(`HTTP ${response.status}`);
    } catch (error) {
      if (!isCurrent()) return null;
      failures += 1;
      if (failures > 5) throw new Error("Chưa lấy được tiến trình do đường truyền bị gián đoạn. File đã được nhận; máy chủ có thể vẫn đang xử lý.");
      onProgress({ stage: "Kết nối gián đoạn, đang lấy lại tiến trình…" });
      await pause(2000);
      continue;
    }
    const job = await jobResponse(response);
    if (!isCurrent()) return null;
    failures = 0;
    if (job.status === "completed") {
      if (!job.result) throw new Error("Máy chủ báo hoàn tất nhưng chưa có kết quả.");
      return job.result;
    }
    if (job.status === "failed") throw new Error(job.error || "Không xử lý được file âm thanh/video này.");
    if (!["queued", "processing"].includes(job.status)) throw new Error("Trạng thái xử lý video không hợp lệ.");
    onProgress(job);
    await pause(1500);
  }
  return null;
}
