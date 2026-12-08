import test from "node:test";
import assert from "node:assert/strict";

import { deviceForKind } from "../../app/static/js/ui/device.js";
import { appKind } from "../../app/static/js/lib/apps.js";
import { forAll, string, oneOf, int } from "./prop.js";

const RUNS = 100;

// Feature: ui-refresh, Property 8: Device mapping
// **Validates: Requirements 7.1, 7.2, 7.5**
test("Feature: ui-refresh, Property 8: deviceForKind is tablet only for messages and social", () => {
  const kinds = oneOf("messages", "social", "mail", "plain");
  const other = string({ maxLen: 12 });
  forAll(
    (r) => (r() < 0.5 ? kinds(r) : other(r)),
    (kind) => {
      const expected = kind === "messages" || kind === "social" ? "tablet" : "browser";
      return deviceForKind(kind) === expected;
    },
    { runs: RUNS },
  );
});

test("Property 8: non-string kinds map to browser", () => {
  for (const v of [undefined, null, 0, {}, [], true]) {
    assert.equal(deviceForKind(v), "browser");
  }
});

test("Property 8: appKind composition maps categories to devices", () => {
  assert.equal(deviceForKind(appKind("sms")), "tablet");
  assert.equal(deviceForKind(appKind("social_media")), "tablet");
  assert.equal(deviceForKind(appKind("email")), "browser");
  assert.equal(deviceForKind(appKind("nope")), "browser");
  assert.equal(deviceForKind(appKind(undefined)), "browser");

  const cats = oneOf("sms", "social_media", "email", "links", "phone");
  forAll(
    (r) => (r() < 0.5 ? cats(r) : string({ maxLen: 10 })(r)),
    (c) => {
      const tablet = c === "sms" || c === "social_media";
      return deviceForKind(appKind(c)) === (tablet ? "tablet" : "browser");
    },
    { runs: RUNS },
  );
  forAll(int(0, 5), (n) => deviceForKind(appKind(n)) === "browser", { runs: 10 });
});
