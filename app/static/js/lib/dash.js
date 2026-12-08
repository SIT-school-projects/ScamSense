// Pure dashboard helpers. No DOM access, so Node can import it.
// Rows come from GET /api/me progress[] (see lib/views.js).

import { categoryName } from "./categories.js";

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
export function groupActivities(progress, kind) {
  const out = { todo: [], done: [] };
  for (const r of rows(progress)) {
    const name = categoryName(r.category);
    let item;
    if (kind === "training") {
      item = {
        kind,
        category: r.category,
        title: `${name} scams`,
        locked: false,
        done: Boolean(r.training_done),
        bestText: "",
      };
    } else {
      const hasBest = r.best_score !== null && r.best_score !== undefined;
      item = {
        kind,
        category: r.category,
        title: `${name} test`,
        locked: !r.training_done,
        done: Boolean(r.passed),
        bestText: hasBest ? `Best ${r.best_score}/${r.total ?? 5}` : "Not attempted",
      };
    }
    (item.done ? out.done : out.todo).push(item);
  }
  return out;
}

// Requirements 5.11, 5.12: case-insensitive match on title and category name.
export function filterActivities(cards, text) {
  const q = String(text ?? "").trim().toLowerCase();
  if (!q) return cards.slice();
  return cards.filter(
    (c) =>
      String(c.title).toLowerCase().includes(q) ||
      categoryName(c.category).toLowerCase().includes(q),
  );
}

// Requirement 4.6
export function certificateCardText(state, expires) {
  if (state === "held") return expires ? `Valid until ${expires}` : "Valid";
  if (state === "eligible") return "Ready - get your certificate";
  return "Pass every category to unlock it";
}
