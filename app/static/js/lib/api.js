// Shared fetch wrapper for the ScamSense JSON API.
// Pure module: uses only global fetch and AbortController, so Node can import it.

export const WAIT_TEXT = "Too many attempts. Please wait a minute and try again.";

const NETWORK_TEXT = "Could not reach the server. Check your connection and try again.";
const SERVER_TEXT = "Something went wrong on our side. Please try again.";
const GENERIC_TEXT = "Something went wrong. Please try again.";

// Returns {ok, status, data}; never throws for HTTP or network errors.
// status 0 means the request did not complete (network failure or timeout).
export async function api(method, path, body, { timeoutMs = 20000, onUnauthorized } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const hasBody = body !== undefined;
  let response;
  try {
    response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: hasBody ? { "Content-Type": "application/json" } : {},
      body: hasBody ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch {
    clearTimeout(timer);
    return { ok: false, status: 0, data: null };
  }

  let data = null;
  try {
    const text = await response.text();
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  } finally {
    clearTimeout(timer);
  }

  if (response.status === 401 && typeof onUnauthorized === "function") {
    onUnauthorized();
  }
  return { ok: response.ok, status: response.status, data };
}

// The text to show for a failed request: the API's `detail` string when present,
// otherwise a generic message for the status.
export function errorText(status, data) {
  const detail = data && typeof data === "object" ? data.detail : undefined;
  if (typeof detail === "string" && detail.trim() !== "") return detail;
  if (status === 0) return NETWORK_TEXT;
  if (status === 429) return WAIT_TEXT;
  if (status >= 500) return SERVER_TEXT;
  return GENERIC_TEXT;
}
