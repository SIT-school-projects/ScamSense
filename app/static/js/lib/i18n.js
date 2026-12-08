// Translated text for page scripts. Pure module: works in Node tests via setCatalog().
//
// In the browser the server puts the catalog for the learner's language (English filled in
// for any missing key) in <script type="application/json" id="i18n"> in base.html.
// Keys and texts live in app/locales/<lang>/*.json. Always use literal keys, e.g.
// t("dash.start"), so tests can check every key exists.

let catalog = null;

export function setCatalog(obj) {
  catalog = obj && typeof obj === "object" ? obj : {};
}

function current() {
  if (catalog === null) {
    catalog = {};
    const block = typeof document !== "undefined" ? document.getElementById("i18n") : null;
    if (block) {
      try {
        const value = JSON.parse(block.textContent || "{}");
        if (value && typeof value === "object" && !Array.isArray(value)) catalog = value;
      } catch {
        catalog = {};
      }
    }
  }
  return catalog;
}

// t("key", {name: "x"}) -> text with {name} filled in. Unknown keys return the key itself.
export function t(key, vars) {
  const text = Object.prototype.hasOwnProperty.call(current(), key) ? current()[key] : key;
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (match, name) =>
    Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : match);
}

// plural("dash.attempts", 3) uses "dash.attempts.one" when n is 1, else "dash.attempts.other".
// {n} is filled in automatically.
export function plural(key, n, vars) {
  return t(`${key}.${n === 1 ? "one" : "other"}`, { n, ...(vars || {}) });
}

// The page language ("en", "zh", "ms" or "ta"), from <html lang>.
export function lang() {
  const value = typeof document !== "undefined" ? document.documentElement.lang : "";
  return ["en", "zh", "ms", "ta"].includes(value) ? value : "en";
}

const LOCALES = { en: "en-GB", zh: "zh-SG", ms: "ms-SG", ta: "ta-SG" };

// "7 Dec 2026" in English; the same date written the local way in other languages.
export function formatDate(value, language = lang()) {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(LOCALES[language] || "en-GB",
    { day: "numeric", month: "short", year: "numeric" }).format(date);
}

// Speech (phone call page): the browser voice and speech-recognition language.
export function speechLang(language = lang()) {
  return { en: "en-SG", zh: "zh-CN", ms: "ms-MY", ta: "ta-IN" }[language] || "en-SG";
}
