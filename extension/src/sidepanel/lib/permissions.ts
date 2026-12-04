function normalisedHostname(hostname: string): string {
  return hostname.replace(/^\[|\]$/g, "").toLowerCase();
}

export function isAllowedApiBaseUrl(value: string): boolean {
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return false;
  }
  if (parsed.protocol === "https:") {
    return true;
  }
  if (parsed.protocol !== "http:") {
    return false;
  }
  // Plain HTTP is only acceptable for a local backend. A remote HTTP origin
  // would put the bearer token on the wire in clear text.
  return ["localhost", "127.0.0.1", "::1"].includes(normalisedHostname(parsed.hostname));
}

export async function ensureOriginPermission(baseUrl: string): Promise<boolean> {
  if (!isAllowedApiBaseUrl(baseUrl)) {
    return false;
  }
  const parsed = new URL(baseUrl);
  const host = normalisedHostname(parsed.hostname);
  if (parsed.protocol === "http:" && ["localhost", "127.0.0.1", "::1"].includes(host)) {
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
