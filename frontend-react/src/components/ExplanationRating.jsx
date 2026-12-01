import { useState } from "react";
import { readJsonResponse } from "../utils/apiResponse";

export default function ExplanationRating({ result, token, apiBase, language }) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const en = language === "en";
  if (!token || !result.scan_id) return null;
  async function rate(usefulness) {
    setBusy(true); setMessage("");
    try {
      const response = await fetch(`${apiBase}/explanation-ratings`, { method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify({ scan_id: result.scan_id, usefulness }) });
      const data = await readJsonResponse(response);
      if (!response.ok) throw new Error(data.detail || "Không lưu được đánh giá");
      setMessage(en ? "Rating saved" : "Đã lưu đánh giá");
    } catch (error) { setMessage(error.message); } finally { setBusy(false); }
  }
  return <section className="media-report"><h4>{en ? "Was this explanation useful?" : "Giải thích này có giúp bạn hiểu và xử lý không?"}</h4><p>{en ? "1 = not useful · 5 = very useful" : "1 = không hữu ích · 5 = rất hữu ích"}</p><div>{[1, 2, 3, 4, 5].map((value) => <button type="button" disabled={busy} key={value} onClick={() => rate(value)} aria-label={`${en ? "Usefulness" : "Mức hữu ích"} ${value}/5`}>{value}/5</button>)}</div><p role="status">{message}</p></section>;
}
