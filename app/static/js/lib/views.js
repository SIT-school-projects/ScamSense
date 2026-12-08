// Pure view logic for page scripts. No DOM access, so Node can import it.
// Field names follow the API as built by B (spec.md section 7).

import { t } from "./i18n.js";

function entries(progress) {
  return (progress && Array.isArray(progress.categories)) ? progress.categories : [];
}

function scoreText(p) {
  if (p.best_score === null || p.best_score === undefined) return t("dash.not_attempted");
  return `${p.best_score} / ${p.total ?? 5}`;
}

// Requirements 8.6–8.9
export function dashboardRows(progress) {
  return entries(progress).map((p) => ({
    category: p.category,
    trainingDone: Boolean(p.training_done),
    locked: !p.training_done,
    attempted: p.best_score !== null && p.best_score !== undefined,
    bestScoreText: scoreText(p),
    passed: Boolean(p.passed),
  }));
}

// True when every enabled category is passed (uses all_passed when present).
export function allPassed(progress) {
  const list = entries(progress);
  if (progress && typeof progress.all_passed === "boolean") return progress.all_passed && list.length > 0;
  return list.length > 0 && list.every((p) => p.passed === true);
}

// Requirements 8.10, 8.11, 12.3
export function certificateState(me) {
  if (me && me.certificate !== null && me.certificate !== undefined) return "held";
  if (allPassed(me && me.progress)) return "eligible";
  return "incomplete";
}

// Requirement 12.2
export function notPassed(progress) {
  return entries(progress)
    .filter((p) => !p.passed)
    .map((p) => ({
      category: p.category,
      href: p.training_done ? `/test/${p.category}` : `/training/${p.category}`,
    }));
}

// Requirements 11.2, 11.4–11.7. `everyPassed` comes from GET /api/progress,
// because the result payload has no all-categories flag.
export function resultView(result, everyPassed = false) {
  const passed = Boolean(result.passed);
  const review = Array.isArray(result.review) ? result.review : [];
  return {
    scoreText: `${result.score} / ${result.total}`,
    passed,
    label: passed ? t("resultpage.passed") : t("resultpage.failed"),
    retake: !passed,
    dashboardLink: passed,
    certificateLink: passed && Boolean(everyPassed),
    items: review.map((i) => ({
      correct: Boolean(i.correct),
      label: i.correct ? t("resultpage.correct") : t("resultpage.incorrect"),
    })),
  };
}

// Requirements 14.4, 14.5
export function percent(rate) {
  if (rate === null || rate === undefined) return t("common.no_attempts");
  return `${Math.round(rate * 100)}%`;
}

// Share of `count` out of `total` as a percentage; "No learners yet" when total is 0.
export function ratio(count, total) {
  if (!total) return t("common.no_learners");
  return percent(count / total);
}

// ---------- Admin dashboard (9 Dec) ----------

// One red-flag row from the admin summary: "8 of 20 missed (40%)".
export function missedText(row) {
  if (!row || !row.seen) return "No answers yet";
  return `${row.missed ?? 0} of ${row.seen} missed (${Math.round((row.miss_rate ?? 0) * 100)}%)`;
}

// "lookalike domain" -> "Lookalike domain".
export function flagLabel(flag) {
  const s = String(flag ?? "");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

// "1 attempt" / "3 attempts"
export function attemptsText(n) {
  const count = Number(n ?? 0);
  return `${count} ${count === 1 ? "attempt" : "attempts"}`;
}

// "Email (60%)", or "Not enough data yet" when the API gives no weakest category.
export function weakestText(summary, nameOf = (k) => k) {
  const key = summary ? summary.weakest_category : null;
  if (key === null || key === undefined) return "Not enough data yet";
  const cats = summary && Array.isArray(summary.categories) ? summary.categories : [];
  const entry = cats.find((c) => c.category === key);
  const rate = entry ? entry.pass_rate : null;
  return rate === null || rate === undefined ? nameOf(key) : `${nameOf(key)} (${percent(rate)})`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAY_MS = 24 * 3600 * 1000;

function startOfDay(d) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

// "Never", "Today", "Yesterday", "3 days ago", or "7 Dec 2026" after 30 days. Local calendar days.
export function lastActiveText(iso, now = new Date()) {
  if (!iso) return "Never";
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return "Never";
  const days = Math.round((startOfDay(now) - startOfDay(then)) / DAY_MS);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days <= 30) return `${days} days ago`;
  return `${then.getDate()} ${MONTHS[then.getMonth()]} ${then.getFullYear()}`;
}

// Case-insensitive match on name or email. Empty query = everyone.
export function filterLearners(learners, query) {
  const list = Array.isArray(learners) ? learners : [];
  const q = String(query ?? "").trim().toLowerCase();
  if (!q) return list.slice();
  return list.filter((l) =>
    String(l.name ?? "").toLowerCase().includes(q) || String(l.email ?? "").toLowerCase().includes(q));
}

// "email_address", not "email": page scripts must not hardcode category keys (static test).
export const SORT_KEYS = ["name", "email_address", "org", "attempts", "last_active", "certificate"];

function sortValue(l, key) {
  switch (key) {
    case "email_address": return String(l.email ?? "").toLowerCase();
    case "attempts": return Number(l.attempts ?? 0);
    case "certificate": return l.has_certificate ? 1 : 0;
    case "last_active": {
      const t = l.last_active ? new Date(l.last_active).getTime() : NaN;
      return Number.isNaN(t) ? null : t;
    }
    default: return String(l[key] ?? "").toLowerCase();
  }
}

// Returns a new, stably sorted array. dir: "asc" | "desc". Missing last_active ("Never")
// always goes last, in both directions.
export function sortLearners(learners, key = "name", dir = "asc") {
  const list = Array.isArray(learners) ? learners : [];
  const sign = dir === "desc" ? -1 : 1;
  return list
    .map((l, i) => ({ l, i, v: sortValue(l, key) }))
    .sort((a, b) => {
      if (a.v === null || b.v === null) {
        if (a.v === b.v) return a.i - b.i;
        return a.v === null ? 1 : -1;
      }
      if (a.v < b.v) return -sign;
      if (a.v > b.v) return sign;
      return a.i - b.i;
    })
    .map((x) => x.l);
}

// Requirement 14.5
export function orBlank(value, text = t("common.no_attempts")) {
  return value === null || value === undefined ? text : value;
}
