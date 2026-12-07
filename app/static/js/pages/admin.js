// Admin_Page: organisation header, stat cards, learner table, CSV export.
// Requirements 2.2, 2.4, 2.7, 14.1–14.10.

import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { percent, orBlank } from "../lib/views.js";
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

function scoreText(value) {
  if (value === null || value === undefined) return orBlank(value);
  const n = Number(value);
  return Number.isFinite(n) ? `${n.toFixed(1)} / 5` : String(value);
}

function orgHeader(org) {
  if (org === null || org === undefined) {
    heading.textContent = "All organisations";
    return el("p", { class: "muted" }, "You are seeing data for every organisation.");
  }
  heading.textContent = org.name || "Your organisation";
  const code = String(org.code ?? "");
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
    statCard("Learners", summary.learner_count ?? 0),
    statCard("Average score", scoreText(summary.average_score)),
    statCard("Weakest category", weakest === null || weakest === undefined ? orBlank(weakest) : displayName(weakest)),
  );
}

function categoryRates(categories) {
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
          el("th", { scope: "col" }, "Test pass rate"),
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
            el("td", {}, percent(c.training_completion_rate)),
            el("td", {}, percent(c.pass_rate)),
          ),
        ),
      ),
    ),
  );
}

function progressText(entry) {
  if (!entry) return "Not started";
  const best = entry.best_score === null || entry.best_score === undefined ? null : entry.best_score;
  if (entry.passed) return best === null ? "Passed" : `Passed (${best}/5)`;
  if (entry.training_completed) return best === null ? "Trained" : `Not passed (${best}/5)`;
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
    const byCategory = new Map((Array.isArray(l.progress) ? l.progress : []).map((p) => [p.category, p]));
    return el(
      "tr",
      {},
      el("th", { scope: "row" }, l.name ?? ""),
      el("td", {}, l.email ?? ""),
      showOrg ? el("td", {}, l.org_name ?? "Individual learner") : null,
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
    orgHeader(summary.org),
    el(
      "div",
      { class: "actions" },
      el("a", { class: "button", href: "/api/admin/export.csv", download: "" }, "Export CSV"),
      el("a", { class: "button button--secondary", href: "/admin/generate" }, "Generate live"),
    ),
    el("h2", {}, "Overview"),
    stats(summary),
    categoryRates(categories),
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
