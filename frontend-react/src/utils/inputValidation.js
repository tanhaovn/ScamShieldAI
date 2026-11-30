export function isValidUrlOrDomain(value) {
  const input = String(value || "").trim();
  if (!input || /\s/.test(input)) return false;
  try {
    const candidate = /^[a-z][a-z0-9+.-]*:\/\//i.test(input) ? input : `https://${input}`;
    const parsed = new URL(candidate);
    if (!["http:", "https:"].includes(parsed.protocol) || !parsed.hostname) return false;
    return parsed.hostname === "localhost"
      || parsed.hostname.includes(".")
      || /^\d{1,3}(\.\d{1,3}){3}$/.test(parsed.hostname);
  } catch {
    return false;
  }
}
