export function hasInsufficientUrlEvidence(result) {
  return result?.webpage?.assessment?.status === "insufficient_evidence"
    || result?.analysis_breakdown?.verdict?.assessment_status === "insufficient_evidence";
}

export function riskScoreText(result, language = "vi") {
  if (hasInsufficientUrlEvidence(result)) return language === "en" ? "Not enough data" : "Chưa đủ dữ liệu";
  return `${Math.min(100, Math.max(0, Number(result?.risk_score) || 0))}/100`;
}
