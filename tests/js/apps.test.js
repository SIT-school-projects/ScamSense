import { test } from "node:test";
import assert from "node:assert/strict";
import { APP_KINDS, appKind, handleOf, initialOf, paragraphsOf } from "../../app/static/js/lib/apps.js";
import { forAll, string, oneOf, int, arrayOf } from "./prop.js";

const KEYS = ["sms", "social_media", "email"];

// --- examples ---

test("appKind maps the three category keys", () => {
  assert.equal(appKind("sms"), "messages");
  assert.equal(appKind("social_media"), "social");
  assert.equal(appKind("email"), "mail");
});

test("appKind gives plain for unknown and inherited keys", () => {
  assert.equal(appKind("phone"), "plain");
  assert.equal(appKind(null), "plain");
  assert.equal(appKind(undefined), "plain");
  assert.equal(appKind("toString"), "plain");
});

test("handleOf lowercases and drops spaces", () => {
  assert.equal(handleOf("Harbor Bank"), "harborbank");
  assert.equal(handleOf("  "), "unknown");
  assert.equal(handleOf(null), "unknown");
});

test("initialOf gives an uppercase first letter or ?", () => {
  assert.equal(initialOf("harbor"), "H");
  assert.equal(initialOf("  bank"), "B");
  assert.equal(initialOf(""), "?");
  assert.equal(initialOf(undefined), "?");
});

test("paragraphsOf splits on blank lines", () => {
  assert.deepEqual(paragraphsOf("a\n\n b \n  \nc\nd"), ["a", "b", "c\nd"]);
  assert.deepEqual(paragraphsOf(""), []);
  assert.deepEqual(paragraphsOf(null), []);
});

// --- properties ---

// Feature: app-designs, Property 1: appKind range
// **Validates: Requirements 1.1**
test("Property 1: appKind is always an app kind; non-plain only for known keys", () => {
  const value = (r) => {
    const pick = int(0, 4)(r);
    if (pick === 0) return oneOf(...KEYS)(r);
    if (pick === 1) return null;
    if (pick === 2) return undefined;
    if (pick === 3) return int(-1000, 1000)(r);
    return string()(r);
  };
  forAll(value, (v) => {
    const k = appKind(v);
    return APP_KINDS.includes(k) && (k !== "plain") === KEYS.includes(v);
  });
});

// Feature: app-designs, Property 2: handleOf shape
// **Validates: Requirements 1.2**
test("Property 2: handleOf is non-empty, lowercase and has no whitespace", () => {
  forAll(string({ maxLen: 30 }), (s) => {
    const h = handleOf(s);
    return h.length > 0 && h === h.toLowerCase() && !/\s/.test(h);
  });
});

// Feature: app-designs, Property 3: Paragraph split round trip
// **Validates: Requirements 1.4**
test("Property 3: paragraphsOf(list.join('\\n\\n')) returns the list", () => {
  // Paragraphs: non-empty, no blank lines, no leading/trailing whitespace.
  const para = (r) => {
    const lines = arrayOf(string({ minLen: 1, maxLen: 12, alphabet: "abcXYZ019.,!?-" }), {
      minLen: 1,
      maxLen: 3,
    })(r);
    return lines.join(oneOf(" ", "\n")(r));
  };
  forAll(arrayOf(para, { minLen: 0, maxLen: 6 }), (list) => {
    assert.deepEqual(paragraphsOf(list.join("\n\n")), list);
    return true;
  });
});
