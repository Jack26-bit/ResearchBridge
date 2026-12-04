export async function ensureOriginPermission(baseUrl: string): Promise<boolean> {
  let parsed: URL;
  try {
    parsed = new URL(baseUrl);
  } catch {
    return false;
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return false;
  }
  if (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1") {
    return true;
  }

  const origin = `${parsed.protocol}//${parsed.host}/*`;
  try {
    // Request directly: it returns true without prompting when the origin is
    // already granted, and it keeps the click's user gesture intact.
    return await chrome.permissions.request({ origins: [origin] });
  } catch {
    return false;
  }
}
