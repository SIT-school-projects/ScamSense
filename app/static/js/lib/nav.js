// Navigation helpers. Pure module: no `document` or `window`, so Node can import it.

const MAX_NEXT_LENGTH = 2048;

// C0 controls, DEL and C1 controls.
const CONTROL_CHARS = /[\u0000-\u001F\u007F-\u009F]/;

/**
 * Return `next` if it is a safe same-origin path, otherwise null.
 * A safe path starts with a single "/" (not "//" or "/\"), has no control
 * characters and is at most 2048 characters long.
 * @param {unknown} next
 * @returns {string | null}
 */
export function safeNext(next) {
  if (typeof next !== "string") return null;
  if (next.length > MAX_NEXT_LENGTH) return null;
  if (!next.startsWith("/")) return null;
  if (next.startsWith("//") || next.startsWith("/\\")) return null;
  if (CONTROL_CHARS.test(next)) return null;
  return next;
}

/**
 * Where to go after a successful login.
 * @param {unknown} next
 * @param {string} role
 * @returns {string}
 */
export function loginDestination(next, role) {
  return safeNext(next) ?? (role === "admin" ? "/admin" : "/dashboard");
}

/**
 * Login page URL that returns the user to `path` afterwards.
 * @param {string} path
 * @returns {string}
 */
export function loginUrl(path) {
  return "/login?next=" + encodeURIComponent(path);
}
