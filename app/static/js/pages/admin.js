// Admin_Page: organisation header, stat cards, learner table, CSV export.
// Requirements 2.2, 2.4, 2.7, 14.1–14.10.

import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { percent, orBlank, ratio } from "../lib/views.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { displayName } from "../main.js";

const container = document.getElementById("admin");
const heading = document.getElementById("admin-heading");

function toLogin() {
  location.assign(loginUrl(location.pathname));
}

// Select the text inside a node so the user can copy it by hand.
function selectText(node) {
  const selection = window.getSelection();
  if (!selection) return;
  const range = document.createRange();
  range.selectNodeContents(node);
  selection.removeAllRanges();
  selection.addRange(range);
}

async function copyCode(code, codeNode, statusNode) {
  let copied = false;
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    try {
      await navigator.clipboard.writeText(code);
      copied = true;
    } catch {
      copied = false;
    }
  }
  const text = copied ? "Code copied" : "Press Ctrl+C to copy";
  if (!copied) selectText(codeNode);
  statusNode.textContent = text;
  announce(text);
}

// summary.org is the org name (null for the seeded admin); summary.org_code is its code.
function orgHeader(orgName, orgCode) {
  if (orgName === null || orgName === undefined) {
    heading.textContent = "All organisations";
    return el("p", { class: "muted" }, "You are seeing data for every organisation.");
  }
  heading.textContent = orgName || "Your organisation";
  const code = String(orgCode ?? "");
  const codeNode = el("p", { class: "code-box", id: "org-code" }, code);
  const copyStatus = el("p", { class: "muted", role: "status" });
  return el(
    "section",
    { class: "stack", "aria-labelledby": "org-code-label" },
    el("p", { id: "org-code-label" }, "Organisation code (share it with your learners):"),
    codeNode,
    el(
      "div",
      { class: "actions" },
      el("button", { type: "button", on: { click: () => copyCode(code, codeNode, copyStatus) } }, "Copy code"),
    ),
    copyStatus,
  );
}

function statCard(label, value) {
  return el(
    "div",
    { class: "stat-card" },
    el("p", { class: "stat-card__label" }, label),
    el("p", { class: "stat-card__value" }, String(value)),
  );
}

function stats(summary) {
  const weakest = summary.weakest_category;
  return el(
    "div",
    { class: "stats" },
    statCard("Learners", summary.learners ?? 0),
    statCard("Certified", summary.certified ?? 0),
    // average_score is a 0–1 fraction across all submitted attempts.
    statCard("Average score", percent(summary.average_score)),
    statCard("Weakest category", weakest === null || weakest === undefined ? orBlank(weakest) : displayName(weakest)),
  );
}

// training_completed and learners_passed are learner counts; pass_rate is per attempt (0–1 or null).
function categoryRates(categories, learnerCount) {
  if (!categories.length) return el("p", { class: "muted" }, "No categories are enabled.");
  return el(
    "div",
    { class: "table-wrap" },
    el(
      "table",
      {},
      el("caption", {}, "Progress by category"),
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          el("th", { scope: "col" }, "Category"),
          el("th", { scope: "col" }, "Training completed"),
          el("th", { scope: "col" }, "Learners passed"),
          el("th", { scope: "col" }, "Test pass rate (per attempt)"),
        ),
      ),
      el(
        "tbody",
        {},
        categories.map((c) =>
          el(
            "tr",
            {},
            el("th", { scope: "row" }, displayName(c.category)),
            el("td", {}, countText(c.training_completed, learnerCount)),
            el("td", {}, countText(c.learners_passed, learnerCount)),
            el("td", {}, `${percent(c.pass_rate)}${c.attempts ? ` (${c.attempts} attempts)` : ""}`),
          ),
        ),
      ),
    ),
  );
}

// "3 of 4 (75%)", or the bare count when there are no learners.
function countText(count, total) {
  const n = Number(count ?? 0);
  return total ? `${n} of ${total} (${ratio(n, total)})` : String(n);
}

function progressText(entry) {
  if (!entry) return "Not started";
  const best = entry.best_score === null || entry.best_score === undefined ? null : entry.best_score;
  const total = entry.total ?? 5;
  if (entry.passed) return best === null ? "Passed" : `Passed (${best}/${total})`;
  if (entry.training_done) return best === null ? "Trained" : `Not passed (${best}/${total})`;
  return "Not started";
}

function learnerTable(learners, categoryKeys, showOrg) {
  if (!learners.length) {
    return el("p", { class: "muted" }, "No learners yet. Share your organisation code to get started.");
  }
  const headers = [
    "Name",
    "Email",
    ...(showOrg ? ["Organisation"] : []),
    "Attempts",
    ...categoryKeys.map((k) => displayName(k)),
    "Certificate",
  ];
  const rows = learners.map((l) => {
    const byCategory = new Map((Array.isArray(l.categories) ? l.categories : []).map((p) => [p.category, p]));
    return el(
      "tr",
      {},
      el("th", { scope: "row" }, l.name ?? ""),
      el("td", {}, l.email ?? ""),
      showOrg ? el("td", {}, l.org ?? "Individual learner") : null,
      el("td", {}, String(l.attempts ?? 0)),
      categoryKeys.map((k) => el("td", {}, progressText(byCategory.get(k)))),
      el("td", {}, l.has_certificate ? "Yes" : "No"),
    );
  });
  return el(
    "div",
    { class: "table-wrap" },
    el(
      "table",
      {},
      el("caption", {}, "Learners"),
      el("thead", {}, el("tr", {}, headers.map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, rows),
    ),
  );
}

function render(summary, learnersData) {
  const categories = Array.isArray(summary.categories) ? summary.categories : [];
  const learners = learnersData && Array.isArray(learnersData.learners) ? learnersData.learners : [];
  const showOrg = summary.org === null || summary.org === undefined;
  clear(container);
  container.append(
    orgHeader(summary.org, summary.org_code),
    el(
      "div",
      { class: "actions" },
      el("a", { class: "button", href: "/api/admin/export.csv", download: "" }, "Export CSV"),
      el("a", { class: "button button--secondary", href: "/admin/generate" }, "Generate live"),
    ),
    el("h2", {}, "Overview"),
    stats(summary),
    categoryRates(categories, summary.learners ?? 0),
    el("h2", {}, "Learners"),
    learnerTable(learners, categories.map((c) => c.category), showOrg),
  );
}

async function load() {
  clear(container);
  container.appendChild(el("p", { class: "muted" }, "Loading organisation progress…"));
  const opts = { onUnauthorized: toLogin };
  const [summary, learners] = await Promise.all([
    api("GET", "/api/admin/summary", undefined, opts),
    api("GET", "/api/admin/learners", undefined, opts),
  ]);
  if (summary.status === 401 || learners.status === 401) return;
  const failed = !summary.ok ? summary : !learners.ok ? learners : null;
  if (failed) {
    const retryable = failed.status === 0 || failed.status >= 500;
    showError(container, errorText(failed.status, failed.data), retryable ? load : undefined);
    return;
  }
  render(summary.data || {}, learners.data);
}

load();
