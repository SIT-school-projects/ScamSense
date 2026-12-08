import { test } from "node:test";
import assert from "node:assert/strict";
import { forAll, int, bool, nullable, arrayOf, record, string, oneOf } from "./prop.js";
import {
  categoryPercent,
  summaryStats,
  barHeightPercent,
  groupActivities,
  filterActivities,
} from "../../app/static/js/lib/dash.js";
import { categoryName } from "../../app/static/js/lib/categories.js";

const row = record({
  category: oneOf("sms", "email", "social_media", "links", "phone", "x_y"),
  training_done: bool,
  passed: bool,
  attempts: int(0, 20),
  best_score: nullable(int(0, 5)),
  total: () => 5,
});
const rowsGen = arrayOf(row, { maxLen: 6 });

test("Feature: ui-refresh, Property 3: Category progress percent", () => {
  // **Validates: Requirements 4.10**
  forAll(row, (r) => {
    const p = categoryPercent(r);
    const want = r.passed ? 100 : r.training_done ? 50 : 0;
    return p === want && [0, 50, 100].includes(p);
  });
});

test("Feature: ui-refresh, Property 4: Summary statistics", () => {
  // **Validates: Requirements 4.9, 4.13**
  forAll(rowsGen, (list) => {
    const s = summaryStats({ categories: list });
    return (
      s.attempts === list.reduce((a, r) => a + r.attempts, 0) &&
      s.trainingDone >= 0 && s.trainingDone <= list.length &&
      s.testsPassed >= 0 && s.testsPassed <= list.length &&
      s.total === list.length
    );
  });
});

test("Feature: ui-refresh, Property 5: Bar height", () => {
  // **Validates: Requirements 4.11**
  const gen = (r) => {
    const total = int(1, 10)(r);
    return { best: nullable(int(0, total))(r), total };
  };
  forAll(gen, ({ best, total }) => {
    const h = barHeightPercent(best, total);
    if (best === null) return h === null;
    return h >= 0 && h <= 100 && Math.abs(h - (best / total) * 100) < 1e-9;
  });
});

test("Feature: ui-refresh, Property 6: Activity grouping partitions the cards", () => {
  // **Validates: Requirements 5.6, 5.7, 5.8**
  forAll(record({ list: rowsGen, kind: oneOf("training", "test") }), ({ list, kind }) => {
    const g = groupActivities({ categories: list }, kind);
    const all = [...g.todo, ...g.done];
    if (all.length !== list.length) return false;
    if (g.todo.some((c) => c.done) || g.done.some((c) => !c.done)) return false;
    return all.every((c) => {
      const src = list.filter((r) => r.category === c.category);
      return kind === "test"
        ? src.some((r) => c.locked === !r.training_done)
        : c.locked === false;
    });
  });
});

test("Feature: ui-refresh, Property 7: Search filter", () => {
  // **Validates: Requirements 5.11, 5.12**
  const cards = (list) => groupActivities({ categories: list }, "test").todo
    .concat(groupActivities({ categories: list }, "training").done);
  forAll(record({ list: rowsGen, text: string({ maxLen: 4, alphabet: "smsEMAILocia _" }) }), ({ list, text }) => {
    const all = [...groupActivities(list, "test").todo, ...groupActivities(list, "test").done];
    const out = filterActivities(all, text);
    const q = text.trim().toLowerCase();
    const matches = (c) =>
      !q || c.title.toLowerCase().includes(q) || categoryName(c.category).toLowerCase().includes(q);
    return out.every(matches) && out.length === all.filter(matches).length &&
      (q !== "" || out.length === all.length);
  });
  assert.equal(cards([]).length, 0);
});
