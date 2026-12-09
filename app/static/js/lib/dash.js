// Pure dashboard helpers. No DOM access, so Node can import it.
// Rows come from GET /api/me progress[] (see lib/views.js).

import { categoryName } from "./categories.js";
import { t } from "./i18n.js";

const PASS_MARK = 4;

function rows(progress) {
  if (Array.isArray(progress)) return progress;
  return progress && Array.isArray(progress.categories) ? progress.categories : [];
}

// Requirement 4.10: not started 0, training done 50, test passed 100.
export function categoryPercent(row) {
  if (row && row.passed) return 100;
  if (row && row.training_done) return 50;
  return 0;
}

// Requirements 4.9, 4.13
export function summaryStats(progress) {
  const list = rows(progress);
  return {
    trainingDone: list.filter((r) => r.training_done).length,
    testsPassed: list.filter((r) => r.passed).length,
    total: list.length,
    attempts: list.reduce((sum, r) => sum + (Number(r.attempts) || 0), 0),
  };
}

// Requirement 4.11: null when not attempted.
export function barHeightPercent(best, total) {
  if (best === null || best === undefined) return null;
  if (!total || total <= 0) return 0;
  return Math.min(1, Math.max(0, best / total)) * 100;
}

export { PASS_MARK };

// Requirements 5.6-5.8. kind: "training" | "test".
export function groupActivities(progress, kind, nameOf = categoryName) {
  const out = { todo: [], done: [] };
  for (const r of rows(progress)) {
    const name = nameOf(r.category);
    let item;
    if (kind === "training") {
      item = {
        kind,
        category: r.category,
        title: t("dashv2.card_training", { name }),
        locked: false,
        done: Boolean(r.training_done),
        bestText: "",
      };
    } else {
      const hasBest = r.best_score !== null && r.best_score !== undefined;
      item = {
        kind,
        category: r.category,
        title: t("test.page_title", { name }),
        locked: !r.training_done,
        done: Boolean(r.passed),
        bestText: hasBest ? t("dashv2.best", { score: r.best_score, total: r.total ?? 5 }) : t("dash.not_attempted"),
      };
    }
    (item.done ? out.done : out.todo).push(item);
  }
  return out;
}

// Requirements 5.11, 5.12: case-insensitive match on title and category name.
export function filterActivities(cards, text, nameOf = categoryName) {
  const q = String(text ?? "").trim().toLowerCase();
  if (!q) return cards.slice();
  return cards.filter(
    (c) =>
      String(c.title).toLowerCase().includes(q) ||
      nameOf(c.category).toLowerCase().includes(q),
  );
}

// Requirement 4.6
export function certificateCardText(state, expires) {
  if (state === "held") return expires ? t("dashv2.valid_until", { date: expires }) : t("dashv2.card_valid");
  if (state === "eligible") return t("dashv2.card_ready");
  return t("dashv2.card_locked");
}

// Which sidebar link to highlight on the dashboard: "dashboard" until the top of
// the Training / Testing card reaches the middle of the screen, then the open tab.
// A page too short for that counts once scrolled to the bottom; a page that can't
// scroll at all counts once the learner picked a tab (`picked`, from the URL hash).
export function activeNavItem({ sectionTop, viewportHeight, scrollY, maxScroll, selectedTab, picked }) {
  const reached = sectionTop <= viewportHeight / 2;
  const atEnd = maxScroll > 1 ? scrollY >= maxScroll - 1 : Boolean(picked);
  return reached || atEnd ? selectedTab : "dashboard";
}
