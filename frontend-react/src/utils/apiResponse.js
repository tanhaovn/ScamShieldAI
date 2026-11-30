export function apiErrorMessage(detail, fallback = "Yêu cầu không thành công") {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => typeof item === "string" ? item : item?.msg).filter(Boolean).join("; ") || fallback;
  }
  return fallback;
}

export async function readJsonResponse(response) {
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(`Máy chủ trả về phản hồi không hợp lệ (HTTP ${response.status}). Vui lòng thử lại.`);
  }
  if (data?.detail) return { ...data, detail: apiErrorMessage(data.detail) };
  return data;
}
