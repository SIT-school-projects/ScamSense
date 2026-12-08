import { test } from "node:test";
import assert from "node:assert/strict";
import { subjectOf } from "../../app/static/js/lib/message.js";
import { string, oneOf, record, forAll } from "./prop.js";

// --- examples ---

test("subjectOf splits a subject line from the body", () => {
  assert.deepEqual(subjectOf("Subject: Hi\nBody"), { subject: "Hi", body: "Body" });
});

test("subjectOf is case-insensitive and trims the subject", () => {
  assert.deepEqual(subjectOf("  SUBJECT:   Your parcel  \nText"), { subject: "Your parcel", body: "Text" });
});

test("subjectOf with only a subject line gives an empty body", () => {
  assert.deepEqual(subjectOf("Subject: Hi"), { subject: "Hi", body: "" });
});

test("subjectOf removes only one leading blank line", () => {
  assert.deepEqual(subjectOf("Subject: Hi\n\n\n\nX"), { subject: "Hi", body: "\n\nX" });
  assert.deepEqual(subjectOf("Subject: Hi\n  \nX"), { subject: "Hi", body: "X" });
});

test("subjectOf treats null, undefined and non-strings as text", () => {
  assert.deepEqual(subjectOf(null), { subject: null, body: "" });
  assert.deepEqual(subjectOf(undefined), { subject: null, body: "" });
  assert.deepEqual(subjectOf(42), { subject: null, body: "42" });
});

test("subjectOf ignores a Subject: line with empty text", () => {
  assert.deepEqual(subjectOf("Subject:"), { subject: null, body: "Subject:" });
  assert.deepEqual(subjectOf("Subject:   \nBody"), { subject: null, body: "Subject:   \nBody" });
});

// --- properties ---

// No line terminators: `.` in the subject regex does not match them.
const LINE_ALPHABET =
  "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-./\\@:?#%&=\t\u0000\u00e9";
const BODY_ALPHABET = "ab \t\n";

// Independent oracle: drop the body's first line if it is blank.
function dropOneBlankLine(b) {
  const i = b.indexOf("\n");
  return i >= 0 && b.slice(0, i).trim() === "" ? b.slice(i + 1) : b;
}

// Feature: immersive-browser, Property 2: Subject extraction round trip
// **Validates: Requirements 4.4**
test("Property 2: subject extraction round trip", () => {
  const gen = record({
    pre: string({ maxLen: 3, alphabet: " \t" }),
    core: string({ minLen: 0, maxLen: 20, alphabet: LINE_ALPHABET }),
    mark: string({ minLen: 1, maxLen: 1, alphabet: "xYz9!" }),
    post: string({ maxLen: 3, alphabet: " \t" }),
    body: string({ maxLen: 30, alphabet: BODY_ALPHABET }),
  });
  forAll(gen, ({ pre, core, mark, post, body }) => {
    const s = pre + core + mark + post; // at least one non-space character
    const out = subjectOf("Subject: " + s + "\n" + body);
    return out.subject === s.trim() && out.body === dropOneBlankLine(body);
  }, { runs: 100 });
});

// Feature: immersive-browser, Property 3: No subject leaves text unchanged
// **Validates: Requirements 4.5**
test("Property 3: text without a subject line is returned unchanged", () => {
  const gen = record({
    // Near misses of a subject line, plus plain text.
    prefix: oneOf("", "Subject:", "subject:  ", "Subjec: x", "Re: Subject: x", "Subject x", "From: a"),
    rest: string({ maxLen: 30 }),
  });
  let checked = 0;
  forAll(gen, ({ prefix, rest }) => {
    const x = prefix + rest;
    const first = x.split("\n")[0];
    if (/^\s*subject:\s*\S/i.test(first)) return true; // outside the property's domain
    checked++;
    const out = subjectOf(x);
    return out.subject === null && out.body === x;
  }, { runs: 100 });
  assert.ok(checked > 20, `too few inputs in domain: ${checked}`);
});
