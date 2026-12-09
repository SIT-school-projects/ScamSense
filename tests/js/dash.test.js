import { test } from "node:test";
import assert from "node:assert/strict";
import { forAll, int, bool, nullable, arrayOf, record, string, oneOf } from "./prop.js";
import {
  categoryPercent,
  summaryStats,
  barHeightPercent,
  groupActivities,
  filterActivities,
  certificateCardText,
  activeNavItem,
} from "../../app/static/js/lib/dash.js";
import { setCatalog } from "../../app/static/js/lib/i18n.js";
import { catalogOf } from "./catalog.js";
import { categoryName } from "../../app/static/js/lib/categories.js";

setCatalog(catalogOf("en"));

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

test("card text and titles come from the catalog", () => {
  setCatalog(catalogOf("en"));
  assert.equal(certificateCardText("held", "7 Dec 2026"), "Valid until 7 Dec 2026");
  assert.equal(certificateCardText("eligible"), "Ready - get your certificate");
  assert.equal(certificateCardText("none"), "Pass every category to unlock it");
  const list = [{ category: "sms", training_done: true, passed: false, best_score: 3, total: 5 }];
  const test = groupActivities(list, "test").todo[0];
  assert.equal(test.title, "Sms test");
  assert.equal(test.bestText, "Best 3/5");
  assert.equal(groupActivities(list, "training").done[0].title, "Sms scams");
  setCatalog(catalogOf("en"));
});

test("zh catalog gives Chinese card text and a display-name search", () => {
  setCatalog(catalogOf("zh"));
  const list = [{ category: "sms", training_done: true, passed: false, best_score: null, total: 5 }];
  const names = { sms: "短信" };
  const cards = groupActivities(list, "training", (c) => names[c]).done;
  assert.equal(cards[0].title, "短信骗局");
  assert.equal(filterActivities(cards, "短信", (c) => names[c]).length, 1);
  assert.equal(groupActivities(list, "test", (c) => names[c]).todo[0].bestText, "还没测试");
  assert.ok(!/[A-Za-z]{3,}/.test(certificateCardText("none")));
  setCatalog(catalogOf("en"));
});
test("activeNavItem: Dashboard until the card's top reaches mid-screen, then the open tab", () => {
  const base = { viewportHeight: 1000, scrollY: 0, maxScroll: 800, selectedTab: "training", picked: false };
  assert.equal(activeNavItem({ ...base, sectionTop: 501 }), "dashboard");
  assert.equal(activeNavItem({ ...base, sectionTop: 500 }), "training");
  assert.equal(activeNavItem({ ...base, sectionTop: -200, selectedTab: "testing" }), "testing");
});

test("activeNavItem: a short page counts once scrolled to the bottom", () => {
  const base = { sectionTop: 700, viewportHeight: 1000, maxScroll: 100, selectedTab: "testing", picked: false };
  assert.equal(activeNavItem({ ...base, scrollY: 50 }), "dashboard");
  assert.equal(activeNavItem({ ...base, scrollY: 100 }), "testing");
});

test("activeNavItem: a page that can't scroll follows the picked tab", () => {
  const base = { sectionTop: 700, viewportHeight: 1000, scrollY: 0, maxScroll: 0, selectedTab: "training" };
  assert.equal(activeNavItem({ ...base, picked: false }), "dashboard");
  assert.equal(activeNavItem({ ...base, picked: true }), "training");
});
