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

// Requirement 14.5
export function orBlank(value, text = t("common.no_attempts")) {
  return value === null || value === undefined ? text : value;
}
