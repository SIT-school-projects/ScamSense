import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setCatalog } from "../../app/static/js/lib/i18n.js";
import { THEMES, THEME_LABELS, nextTheme } from "../../app/static/js/lib/theme.js";
import { forAll, oneOf, string } from "./prop.js";

// --- examples ---

test("nextTheme follows system -> light -> dark -> contrast -> system", () => {
  assert.equal(nextTheme("system"), "light");
  assert.equal(nextTheme("light"), "dark");
  assert.equal(nextTheme("dark"), "contrast");
  assert.equal(nextTheme("contrast"), "system");
});

test("nextTheme treats unknown values as system and returns light", () => {
  for (const v of ["", "blue", "System", undefined, null, 0, {}]) {
    assert.equal(nextTheme(v), "light");
  }
});

test("THEME_LABELS has a label for every theme", () => {
  setCatalog(JSON.parse(readFileSync(new URL("../../app/locales/en.json", import.meta.url), "utf8")));
  assert.deepEqual(Object.keys(THEME_LABELS).sort(), [...THEMES].sort());
  assert.equal(THEME_LABELS.contrast, "High contrast");
});

// --- Property 1: Theme cycle ---
// **Validates: Requirements 3.1**

const anyValue = (r) =>
  r() < 0.5 ? oneOf(...THEMES)(r) : oneOf(undefined, null, 42, true, {}, [])(r) ?? string()(r);

test("Property 1: nextTheme always returns a theme in THEMES", () => {
  forAll(anyValue, (v) => THEMES.includes(nextTheme(v)));
  forAll(string(), (v) => THEMES.includes(nextTheme(v)));
});

test("Property 1: four steps return to the start and each step is the next in order", () => {
  forAll(oneOf(...THEMES), (t) => {
    const i = THEMES.indexOf(t);
    assert.equal(nextTheme(t), THEMES[(i + 1) % THEMES.length]);
    assert.equal(nextTheme(nextTheme(nextTheme(nextTheme(t)))), t);
    return true;
  });
});
