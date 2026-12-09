// Category -> app kind mapping and small text helpers for the app shell.
// Pure module: no DOM access, so it can run in Node tests.
// This is the only page-side module (with ui/apps.js) that names category keys.
import { t } from "./i18n.js";

/** Every app kind the shell can draw. */
export const APP_KINDS = ["messages", "social", "mail", "phone", "plain"];

const BY_CATEGORY = { sms: "messages", social_media: "social", email: "mail", phone: "phone" };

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
 * Avatar initial: first letter of the trimmed name, uppercased; "?" when empty.
 * Uses a whole grapheme so Tamil and Chinese names are not cut in the middle of a letter.
 * @param {unknown} name
 * @returns {string}
 */
export function initialOf(name) {
  const s = String(name ?? "").trim();
  if (!s) return "?";
  let first;
  if (typeof Intl !== "undefined" && typeof Intl.Segmenter === "function") {
    first = new Intl.Segmenter(undefined, { granularity: "grapheme" }).segment(s)[Symbol.iterator]().next().value.segment;
  } else {
    first = Array.from(s)[0];
  }
  return first.toUpperCase();
}

/**
 * Split a stored option ("Scam: reason" / "Legitimate: reason"). The English prefix is
 * stored data; only the label the learner sees is translated.
 * @param {unknown} option
 * @returns {{verdict: "scam"|"legit"|null, reason: string}}
 */
export function parseOption(option) {
  const s = String(option ?? "");
  const m = /^\s*(scam|legitimate)\s*:\s*([\s\S]*)$/i.exec(s);
  if (!m) return { verdict: null, reason: s };
  return { verdict: m[1].toLowerCase() === "scam" ? "scam" : "legit", reason: m[2] };
}

/**
 * Option text for display: the English prefix is replaced by a translated label.
 * @param {unknown} option
 * @returns {string}
 */
export function optionText(option) {
  const { verdict, reason } = parseOption(option);
  if (!verdict) return String(option ?? "");
  return t("option.line", { label: t(verdict === "scam" ? "option.scam" : "option.legit"), reason });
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
