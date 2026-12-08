import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { setCatalog } from "../../app/static/js/lib/i18n.js";

// Load the merged English catalog (en.json plus en/*.json), as the server does.
const LOCALES = new URL("../../app/locales/", import.meta.url);
const catalog = JSON.parse(readFileSync(new URL("en.json", LOCALES), "utf8"));
for (const file of readdirSync(new URL("en/", LOCALES))) {
  if (file.endsWith(".json")) Object.assign(catalog, JSON.parse(readFileSync(new URL(`en/${file}`, LOCALES), "utf8")));
}
setCatalog(catalog);
import { api, errorText, waitText } from "../../app/static/js/lib/api.js";

// --- errorText ---

test("errorText returns a string detail", () => {
  assert.equal(errorText(400, { detail: "Email already registered" }), "Email already registered");
});

test("errorText prefers detail over the 429 text", () => {
  assert.equal(errorText(429, { detail: "Slow down" }), "Slow down");
});

test("errorText ignores a missing detail", () => {
  assert.equal(errorText(400, {}), "Something went wrong. Please try again.");
  assert.equal(errorText(400, null), "Something went wrong. Please try again.");
});

test("errorText ignores a non-string detail (FastAPI validation array)", () => {
  const data = { detail: [{ loc: ["body", "email"], msg: "field required", type: "missing" }] };
  assert.equal(errorText(422, data), "Something went wrong. Please try again.");
});

test("errorText gives generic text per status", () => {
  assert.equal(errorText(0, null), "Could not reach the server. Check your connection and try again.");
  assert.equal(errorText(429, null), waitText());
  assert.equal(waitText(), "Too many attempts. Please wait a minute and try again.");
  assert.equal(errorText(500, null), "Something went wrong on our side. Please try again.");
  assert.equal(errorText(503, { detail: "" }), "Something went wrong on our side. Please try again.");
});

test("errorText uses the page language and keeps the server detail", () => {
  setCatalog({ "api.generic": "出了点问题。请再试一次。" });
  try {
    assert.equal(errorText(400, null), "出了点问题。请再试一次。");
    assert.equal(errorText(400, { detail: "服务器消息" }), "服务器消息");
  } finally {
    setCatalog(catalog);
  }
});

// --- api() with a stubbed fetch ---

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

function stubFetch(status, bodyText) {
  const calls = [];
  globalThis.fetch = async (path, opts) => {
    calls.push({ path, opts });
    return new Response(bodyText, { status });
  };
  return calls;
}

test("api sends JSON with same-origin credentials", async () => {
  const calls = stubFetch(200, JSON.stringify({ ok: true }));
  const res = await api("POST", "/api/login", { email: "a@b.co", password: "x" });
  assert.deepEqual(res, { ok: true, status: 200, data: { ok: true } });
  const { path, opts } = calls[0];
  assert.equal(path, "/api/login");
  assert.equal(opts.method, "POST");
  assert.equal(opts.credentials, "same-origin");
  assert.equal(opts.headers["Content-Type"], "application/json");
  assert.equal(opts.body, JSON.stringify({ email: "a@b.co", password: "x" }));
});

test("api sends no body or content type without a body", async () => {
  const calls = stubFetch(200, "{}");
  await api("GET", "/api/me");
  assert.deepEqual(calls[0].opts.headers, {});
  assert.equal(calls[0].opts.body, undefined);
});

test("api returns HTTP errors without throwing and parses detail", async () => {
  stubFetch(400, JSON.stringify({ detail: "Bad" }));
  const res = await api("POST", "/api/register", {});
  assert.deepEqual(res, { ok: false, status: 400, data: { detail: "Bad" } });
});

test("api returns data null for a non-JSON body", async () => {
  stubFetch(500, "Internal Server Error");
  const res = await api("GET", "/api/me");
  assert.deepEqual(res, { ok: false, status: 500, data: null });
});

test("api calls onUnauthorized on 401 only", async () => {
  let count = 0;
  stubFetch(401, JSON.stringify({ detail: "Not logged in" }));
  const res = await api("GET", "/api/me", undefined, { onUnauthorized: () => count++ });
  assert.equal(res.status, 401);
  assert.equal(count, 1);

  stubFetch(403, "{}");
  await api("GET", "/api/me", undefined, { onUnauthorized: () => count++ });
  assert.equal(count, 1);
});

test("api returns status 0 on network failure", async () => {
  globalThis.fetch = async () => {
    throw new TypeError("Failed to fetch");
  };
  assert.deepEqual(await api("GET", "/api/me"), { ok: false, status: 0, data: null });
});

test("api returns status 0 on timeout", async () => {
  globalThis.fetch = (path, opts) =>
    new Promise((resolve, reject) => {
      opts.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
    });
  assert.deepEqual(await api("GET", "/api/me", undefined, { timeoutMs: 10 }), {
    ok: false,
    status: 0,
    data: null,
  });
});
