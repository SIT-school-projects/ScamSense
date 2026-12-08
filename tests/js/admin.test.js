import { test } from "node:test";
import assert from "node:assert/strict";
import {
  attemptsText, weakestText, lastActiveText, filterLearners, sortLearners,
} from "../../app/static/js/lib/views.js";

test("attemptsText pluralises", () => {
  assert.equal(attemptsText(1), "1 attempt");
  assert.equal(attemptsText(0), "0 attempts");
  assert.equal(attemptsText(3), "3 attempts");
  assert.equal(attemptsText(null), "0 attempts");
});

test("weakestText shows rate or 'not enough data'", () => {
  const cats = [{ category: "email", pass_rate: 0.6 }, { category: "sms", pass_rate: 0.9 }];
  const name = (k) => ({ email: "Email", sms: "SMS" }[k]);
  assert.equal(weakestText({ weakest_category: "email", categories: cats }, name), "Email (60%)");
  assert.equal(weakestText({ weakest_category: null, categories: cats }, name), "Not enough data yet");
  assert.equal(weakestText({}, name), "Not enough data yet");
  assert.equal(weakestText(null), "Not enough data yet");
  assert.equal(weakestText({ weakest_category: "sms", categories: [] }, name), "SMS");
});

test("lastActiveText uses relative days, then a date", () => {
  const now = new Date(2026, 11, 9, 15, 0);
  assert.equal(lastActiveText(null, now), "Never");
  assert.equal(lastActiveText("not a date", now), "Never");
  assert.equal(lastActiveText(new Date(2026, 11, 9, 1, 0).toISOString(), now), "Today");
  assert.equal(lastActiveText(new Date(2026, 11, 8, 23, 0).toISOString(), now), "Yesterday");
  assert.equal(lastActiveText(new Date(2026, 11, 4, 12, 0).toISOString(), now), "5 days ago");
  assert.equal(lastActiveText(new Date(2026, 9, 1, 12, 0).toISOString(), now), "1 Oct 2026");
});

const PEOPLE = [
  { name: "bob", email: "b@x.example", attempts: 2, last_active: "2026-12-05T00:00:00Z", has_certificate: false },
  { name: "Ann", email: "ANN@x.example", attempts: 5, last_active: null, has_certificate: true },
  { name: "Cy", email: "c@x.example", attempts: 2, last_active: "2026-12-08T00:00:00Z", has_certificate: false },
];

test("filterLearners matches name or email, any case", () => {
  assert.deepEqual(filterLearners(PEOPLE, "  ann ").map((l) => l.name), ["Ann"]);
  assert.deepEqual(filterLearners(PEOPLE, "C@X").map((l) => l.name), ["Cy"]);
  assert.equal(filterLearners(PEOPLE, "").length, 3);
  assert.deepEqual(filterLearners(null, "a"), []);
});

test("sortLearners sorts without mutating, stable, Never last both ways", () => {
  const copy = PEOPLE.slice();
  assert.deepEqual(sortLearners(PEOPLE, "name").map((l) => l.name), ["Ann", "bob", "Cy"]);
  assert.deepEqual(sortLearners(PEOPLE, "name", "desc").map((l) => l.name), ["Cy", "bob", "Ann"]);
  assert.deepEqual(sortLearners(PEOPLE, "email_address").map((l) => l.name), ["Ann", "bob", "Cy"]);
  assert.deepEqual(sortLearners(PEOPLE, "attempts").map((l) => l.name), ["bob", "Cy", "Ann"]);
  assert.deepEqual(sortLearners(PEOPLE, "last_active").map((l) => l.name), ["bob", "Cy", "Ann"]);
  assert.deepEqual(sortLearners(PEOPLE, "last_active", "desc").map((l) => l.name), ["Cy", "bob", "Ann"]);
  assert.deepEqual(sortLearners(PEOPLE, "certificate", "desc").map((l) => l.name), ["Ann", "bob", "Cy"]);
  assert.deepEqual(PEOPLE, copy);
});

test("missedText and flagLabel for the red-flag table", async () => {
  const { missedText, flagLabel } = await import("../../app/static/js/lib/views.js");
  assert.equal(missedText({ flag: "lookalike domain", seen: 20, missed: 8, miss_rate: 0.4 }), "8 of 20 missed (40%)");
  assert.equal(missedText({ seen: 0 }), "No answers yet");
  assert.equal(missedText(null), "No answers yet");
  assert.equal(flagLabel("lookalike domain"), "Lookalike domain");
  assert.equal(flagLabel(undefined), "");
});
