import { test } from "node:test";
import assert from "node:assert/strict";
import { forAll, oneOf, string } from "./prop.js";
import { nextPasswordType, togglePassword } from "../../app/static/js/ui/password.js";
import { setCatalog } from "../../app/static/js/lib/i18n.js";
import { catalogOf } from "./catalog.js";

setCatalog(catalogOf("en"));

test("Feature: ui-refresh, Property 9: Password type toggle is an involution", () => {
  // **Validates: Requirements 3.7**
  forAll(oneOf("password", "text"), (type) => {
    const once = nextPasswordType(type);
    return once !== type && nextPasswordType(once) === type;
  });
});

test("nextPasswordType switches password <-> text", () => {
  assert.equal(nextPasswordType("password"), "text");
  assert.equal(nextPasswordType("text"), "password");
});

test("nextPasswordType maps any other input to password", () => {
  // Per the code: only "password" yields "text"; everything else yields "password".
  forAll(string({ maxLen: 12 }), (s) => s === "password" || nextPasswordType(s) === "password");
  assert.equal(nextPasswordType(undefined), "password");
  assert.equal(nextPasswordType(null), "password");
});

test("togglePassword sets a translated label", () => {
  const button = { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } };
  const input = { type: "password" };
  togglePassword(input, button);
  assert.equal(button.attrs["aria-label"], "Hide password");
  setCatalog(catalogOf("zh"));
  togglePassword(input, button);
  assert.equal(button.attrs["aria-label"], "显示密码");
  setCatalog(catalogOf("en"));
});