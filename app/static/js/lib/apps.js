// Category -> app kind mapping and small text helpers for the app shell.
// Pure module: no DOM access, so it can run in Node tests.
// This is the only page-side module (with ui/apps.js) that names category keys.

/** Every app kind the shell can draw. */
export const APP_KINDS = ["messages", "social", "mail", "plain"];

const BY_CATEGORY = { sms: "messages", social_media: "social", email: "mail" };

/**
 * App kind for a category key. Unknown values (including null/undefined) give "plain".
 * @param {unknown} category
 * @returns {"messages"|"social"|"mail"|"plain"}
 */
export function appKind(category) {
  return Object.prototype.hasOwnProperty.call(BY_CATEGORY, category)
    ? BY_CATEGORY[category]
    : "plain";
}

/**
 * Social handle for a display name: lowercased, all whitespace removed,
 * "unknown" when empty. Renderers add the "@". "Harbor Bank" -> "harborbank".
 * @param {unknown} name
 * @returns {string}
 */
export function handleOf(name) {
  const h = String(name ?? "").toLowerCase().replace(/\s+/g, "");
  return h || "unknown";
}

/**
 * Avatar initial: first character of the trimmed name, uppercased; "?" when empty.
 * @param {unknown} name
 * @returns {string}
 */
export function initialOf(name) {
  const s = String(name ?? "").trim();
  return s ? s.charAt(0).toUpperCase() : "?";
}

/**
 * Paragraphs of a body: split on blank lines, trimmed, empty parts dropped.
 * @param {unknown} body
 * @returns {string[]}
 */
export function paragraphsOf(body) {
  return String(body ?? "")
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);
}
