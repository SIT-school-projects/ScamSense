// Smoke test: start every page script in a fake browser and let it render.
//
// This catches runtime errors that only show up when a page runs (a missing import, a null
// element, a bad API field), which no unit test sees. For each page script, in English and
// Tamil, with a "done", "ready", "fresh" account or a server that is down:
//   1. build the page from its template (real ids), with the real translation catalog,
//   2. import the script (fresh module instance),
//   3. let promises settle, then click / type / submit every control that has a listener,
//      round after round, so the whole flow (start test, answer, finish...) runs,
//   4. fail on any uncaught exception, unhandled rejection or event-handler error, any request
//      to an API route the fake does not know, and a root that still shows its loading text.
import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { catalogOf } from "./catalog.js";
import { install, FakeEvent } from "./fake_dom.js";
import { createApi, CATEGORIES, CHECK_LINKS, CHECK_PHONES } from "./fake_api.js";
import { setCatalog } from "../../app/static/js/lib/i18n.js";

const PAGES_DIR = new URL("../../app/static/js/pages/", import.meta.url);
const LANGS = ["en", "ta"];
const VARIANTS = ["done", "ready", "fresh", "down"];

// One entry per page script. `root` is the element that shows the loading text and must be
// filled in (`rootNeedsApi`: it starts empty and only a successful request fills it). Scripts without a spec fail the "every page script has a spec" test below.
const SPECS = {
  admin: { templates: ["admin.html"], path: "/admin", root: "admin" },
  admin_generate: { templates: ["admin_generate.html"], path: "/admin/generate", mainData: { callCategory: "phone" }, root: "generate-root", rootNeedsApi: true },
  call: { templates: ["test.html"], path: "/test/phone", mainData: { category: "phone" }, root: "call-root", rootNeedsApi: true },
  certificate: { templates: ["certificate.html"], path: "/certificate", root: "certificate" },
  check: { templates: ["check.html"], path: "/check", expectCalls: ["POST /api/check"] },
  dashboard: { templates: ["dashboard.html"], path: "/dashboard", root: "dashboard" },
  login: { templates: ["login.html"], path: "/login", search: "?next=/dashboard" },
  org_register: { templates: ["org_register.html"], path: "/org/register" },
  register: { templates: ["register.html"], path: "/register" },
  result: { templates: ["result.html"], path: "/result/123", mainData: { attemptId: "123" }, root: "result-root" },
  test: { templates: ["test.html"], path: "/test/sms", mainData: { category: "sms" }, root: "test-app", rootNeedsApi: true },
};

// The training page runs once per category (each uses a different app look: mail or chat).
const RUNS = [];
for (const [page, spec] of Object.entries(SPECS)) RUNS.push({ page, ...spec });
for (const category of CATEGORIES) {
  RUNS.push({ page: "training", label: `training/${category}`, templates: ["training.html"], path: `/training/${category}`,
    mainData: { category }, root: "training-root" });
}

const tick = () => new Promise((resolve) => setImmediate(resolve));

async function settle(api, ticks = 40) {
  for (let i = 0; i < ticks || api.inflight() > 0; i += 1) {
    await tick();
    if (i > 2000) break;
  }
}

function visible(node) {
  for (let n = node; n && n.getAttribute; n = n.parentNode) if (n.hasAttribute("hidden")) return false;
  return !node.hasAttribute("disabled");
}

const hasListener = (node, type) => (node._listeners.get(type) || []).length > 0;

// Act like a person, one round at a time: type into the text boxes, pick one radio button in each
// group that has none picked, submit each form (again for every newly picked radio, so quizzes
// that reuse a form keep going) and click every enabled button or link once. Events go to the
// element the user would touch and bubble up, so scripts that listen on a parent see the right
// event.target. Returns how many things were done.
function actLikeAUser(env, memory) {
  const doc = env.document;
  const all = () => doc._root.querySelectorAll("*");
  let count = 0;
  const fire = (node, type) => { node.dispatchEvent(new FakeEvent(type)); count += 1; };

  for (const input of all().filter((n) => (n.localName === "input" || n.localName === "textarea") && visible(n))) {
    if (memory.typed.has(input)) continue;
    const type = input.type;
    if (["radio", "checkbox", "file", "hidden", "button", "submit"].includes(type)) continue;
    memory.typed.add(input);
    if (type === "email") input.value = "lee@example.com";
    else if (type === "password") input.value = "Password123";
    else if (input.name === "org_code") input.value = "SIT-2026";
    else if (input.localName === "textarea") input.value = "Your parcel fee is unpaid. Pay now at quickbox-delivery.example";
    else input.value = "Lee Tan";
    fire(input, "input");
  }

  const groups = new Map();
  for (const radio of all().filter((n) => n.type === "radio" && n.localName === "input" && visible(n))) {
    const key = `${radio.name}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(radio);
  }
  for (const radios of groups.values()) {
    if (radios.some((r) => r.checked)) continue;
    radios[0].checked = true;
    fire(radios[0], "click");
    fire(radios[0], "change");
  }

  for (const form of all().filter((n) => n.localName === "form" && visible(n) && hasListener(n, "submit"))) {
    const picked = form.querySelectorAll('input[type="radio"]').find((r) => r.checked) || null;
    if (memory.submitted.has(form) && memory.submitted.get(form) === picked) continue;
    memory.submitted.set(form, picked);
    fire(form, "submit");
  }

  for (const node of all().filter((n) => ["button", "a"].includes(n.localName) && visible(n))) {
    if (memory.clicked.has(node)) continue;
    if (node.localName === "button" && node.type === "submit" && node.closest("form")) continue;
    memory.clicked.add(node);
    fire(node, "click");
  }
  return count;
}
async function runPage(run, lang, variant) {
  const catalog = catalogOf(lang);
  const categoryNames = Object.fromEntries(CATEGORIES.map((c) => [c, catalog[`category.${c}`] || c]));
  const env = install({ pathname: run.path, search: run.search || "", lang, catalog, categoryNames,
    templateFiles: run.templates, mainData: run.mainData || {} });
  const api = createApi({ lang, variant });
  Object.defineProperty(globalThis, "fetch", { value: api.fetch, configurable: true, writable: true });
  setCatalog(catalog);

  const problems = [];
  const onRejection = (reason) => problems.push(`unhandled rejection: ${reason && reason.stack || reason}`);
  const onException = (error) => problems.push(`uncaught exception: ${error && error.stack || error}`);
  process.on("unhandledRejection", onRejection);
  process.on("uncaughtException", onException);

  const root = run.root ? env.document.getElementById(run.root) : null;
  const initial = root ? [...root.childNodes] : [];
  try {
    if (run.root) assert.ok(root, `template has no #${run.root}`);
    const url = new URL(`../../app/static/js/pages/${run.page}.js?run=${run.page}-${lang}-${variant}-${run.path}`, import.meta.url);
    try {
      await import(url.href);
    } catch (error) {
      problems.push(`import failed: ${error && error.stack || error}`);
    }
    await settle(api);
    const memory = { typed: new Set(), submitted: new Map(), clicked: new Set() };
    for (let round = 0; round < 40; round += 1) {
      if (actLikeAUser(env, memory) === 0) break;
      await settle(api);
    }
    await settle(api);
    await tick();
  } finally {
    process.off("unhandledRejection", onRejection);
    process.off("uncaughtException", onException);
  }
  const result = { env, api, problems, root, initial };
  env.teardown();
  return result;
}

test("every page script has a smoke spec", () => {
  const files = readdirSync(PAGES_DIR).filter((f) => f.endsWith(".js")).map((f) => f.slice(0, -3)).sort();
  const missing = files.filter((f) => !(f in SPECS) && f !== "training");
  assert.deepEqual(missing, [], `add these pages to SPECS in tests/js/pages_smoke.test.js: ${missing}`);
  assert.ok(files.includes("training"));
});

for (const run of RUNS) {
  for (const lang of LANGS) {
    for (const variant of VARIANTS) {
      const name = `${run.label || run.page} renders without errors (${lang}, ${variant})`;
      test(name, async () => {
        const { env, api, problems, root, initial } = await runPage(run, lang, variant);
        if (process.env.SMOKE_TRACE) console.log(name, api.calls.map((c) => `${c.method} ${c.path}`).join(" | "), "| navigations:", env.navigations.join(","));
        const all = [...problems, ...env.errors.map((e) => `event handler error: ${e && e.stack || e}`),
          ...api.missing.map((r) => `request to an API route the fake does not know: ${r}`)];
        assert.deepEqual(all, [], all.join("\n"));
        for (const call of run.expectCalls || []) {
          assert.ok(api.calls.some((c) => `${c.method} ${c.path}` === call), `page never made the request ${call}`);
        }
        // Roots that start empty are only filled by a successful request, so they stay empty when the API is down.
        if (root && !(run.rootNeedsApi && variant === "down")) {
          assert.ok(root.childNodes.length > 0, `#${run.root} stayed empty`);
          for (const node of initial) {
            assert.ok(node.parentNode !== root, `loading placeholder still in #${run.root}: ${node.textContent}`);
          }
        }
      });
    }
  }
}

test("check page: link and phone addresses are never inside an <a>, except official pages", async () => {
  // Drive the page by hand: the generic runner also clicks "Check another message", which clears the result.
  const catalog = catalogOf("en");
  const env = install({ pathname: "/check", search: "", lang: "en", catalog, categoryNames: {}, templateFiles: ["check.html"], mainData: {} });
  const api = createApi({ lang: "en", variant: "done" });
  Object.defineProperty(globalThis, "fetch", { value: api.fetch, configurable: true, writable: true });
  setCatalog(catalog);
  await import(new URL("../../app/static/js/pages/check.js?run=links-test", import.meta.url).href);
  env.document.getElementById("check-text").value = "Pay now at hxxps://dbs-sg-secure.com/login";
  env.document.getElementById("check-form").dispatchEvent(new FakeEvent("submit"));
  await settle(api);
  env.teardown();
  const result = env.document.getElementById("check-result");
  const text = result.textContent;
  for (const item of [...CHECK_LINKS, ...CHECK_PHONES]) assert.ok(text.includes(item.display), `missing ${item.display}`);
  const codes = result.querySelectorAll("code.check-item__address");
  assert.equal(codes.length, CHECK_LINKS.length + CHECK_PHONES.length);
  for (const code of codes) {
    for (let n = code; n; n = n.parentNode) assert.notEqual(n.localName, "a", `address inside a link: ${code.textContent}`);
  }
  const anchors = result.querySelectorAll("a");
  for (const a of anchors) {
    for (const item of [...CHECK_LINKS, ...CHECK_PHONES]) assert.ok(!a.textContent.includes(item.display), "link text is an address");
    const href = a.getAttribute("href");
    assert.ok(href.startsWith("/training/") || /^https:\/\/([a-z.]*\.gov\.sg|www\.scamalert\.sg)(\/|$)/.test(href), `unexpected href ${href}`);
    if (href.startsWith("https://")) assert.match(a.getAttribute("rel"), /noopener/);
  }
  assert.ok(anchors.some((a) => a.getAttribute("href").includes("scamalert.sg")), "reported_official page should be linked");
  assert.ok(result.querySelector("details.check-recover"), "recovery panel missing");
});