// Learner dashboard: Training and Testing tabs plus the certificate banner.
// Requirements 2.2, 2.4, 2.7, 2.8, 8.1–8.11.

import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { dashboardRows, certificateState } from "../lib/views.js";
import { el, clear, showError } from "../ui/dom.js";
import { displayName } from "../main.js";

const TABS = [
  { id: "training", label: "Training" },
  { id: "testing", label: "Testing" },
];

const container = document.getElementById("dashboard");
const heading = document.getElementById("dashboard-heading");

function toLogin() {
  location.assign(loginUrl(location.pathname + location.hash));
}

function formatDate(value) {
  const date = new Date(value);
  if (value === null || value === undefined || Number.isNaN(date.getTime())) {
    return value === null || value === undefined ? "" : String(value);
  }
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function badge(text, kind) {
  return el("span", { class: ["status", `status--${kind}`] }, text);
}

function trainingRow(row) {
  const name = displayName(row.category);
  return el(
    "li",
    { class: "cat-row" },
    el("span", { class: "cat-row__name" }, name),
    row.trainingDone ? badge("Completed", "ok") : badge("Not started", "warn"),
    el(
      "a",
      { class: "button", href: `/training/${encodeURIComponent(row.category)}` },
      row.trainingDone ? "Review training" : "Start training",
      el("span", { class: "visually-hidden" }, `: ${name}`),
    ),
  );
}

function testingRow(row) {
  const name = displayName(row.category);
  if (row.locked) {
    return el(
      "li",
      { class: "cat-row" },
      el("span", { class: "cat-row__name" }, name),
      badge("Locked", "warn"),
      el("span", { class: "muted" }, "Complete training to unlock"),
      el(
        "a",
        { class: "button button--secondary", href: `/training/${encodeURIComponent(row.category)}` },
        "Go to training",
        el("span", { class: "visually-hidden" }, `: ${name}`),
      ),
    );
  }
  const attempted = row.bestScoreText !== "Not attempted";
  return el(
    "li",
    { class: "cat-row" },
    el("span", { class: "cat-row__name" }, name),
    el("span", {}, `Best score: ${row.bestScoreText}`),
    row.passed ? badge("Passed", "ok") : badge("Not passed", "bad"),
    el(
      "a",
      { class: "button", href: `/test/${encodeURIComponent(row.category)}` },
      attempted ? "Retake test" : "Take test",
      el("span", { class: "visually-hidden" }, `: ${name}`),
    ),
  );
}

function certificateBanner(me) {
  const state = certificateState(me);
  if (state === "held") {
    return el(
      "div",
      { class: "success-box" },
      el("p", {}, `Your certificate is valid until ${formatDate(me.certificate.expires_at)}.`),
      el("a", { href: "/certificate" }, "View your certificate"),
    );
  }
  if (state === "eligible") {
    return el(
      "div",
      { class: "success-box" },
      el("p", {}, "You have passed every category."),
      el("a", { class: "button", href: "/certificate" }, "Get your certificate"),
    );
  }
  return el("p", { class: "muted" }, "Pass every test to get your certificate of training completion.");
}

function buildTabs(rows) {
  const tabButtons = [];
  const panels = [];

  function select(id, { focus = false, updateHash = true } = {}) {
    TABS.forEach((tab, i) => {
      const selected = tab.id === id;
      tabButtons[i].setAttribute("aria-selected", selected ? "true" : "false");
      tabButtons[i].tabIndex = selected ? 0 : -1;
      panels[i].hidden = !selected;
      if (selected && focus) tabButtons[i].focus();
    });
    if (updateHash && location.hash !== `#${id}`) {
      history.replaceState(null, "", `${location.pathname}${location.search}#${id}`);
    }
  }

  function onKeydown(event) {
    const index = tabButtons.indexOf(event.currentTarget);
    let next = null;
    if (event.key === "ArrowRight") next = (index + 1) % TABS.length;
    else if (event.key === "ArrowLeft") next = (index - 1 + TABS.length) % TABS.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = TABS.length - 1;
    if (next === null) return;
    event.preventDefault();
    select(TABS[next].id, { focus: true });
  }

  TABS.forEach((tab) => {
    const button = el(
      "button",
      {
        type: "button",
        role: "tab",
        id: `tab-${tab.id}`,
        "aria-controls": `panel-${tab.id}`,
        "aria-selected": "false",
        tabindex: "-1",
        on: { click: () => select(tab.id), keydown: onKeydown },
      },
      tab.label,
    );
    tabButtons.push(button);
  });

  const empty = el("p", { class: "muted" }, "No categories are available yet.");
  panels.push(
    el(
      "div",
      { role: "tabpanel", id: "panel-training", "aria-labelledby": "tab-training", tabindex: "0" },
      rows.length ? el("ul", { class: "cat-list" }, rows.map(trainingRow)) : empty,
    ),
    el(
      "div",
      { role: "tabpanel", id: "panel-testing", "aria-labelledby": "tab-testing", tabindex: "0" },
      rows.length ? el("ul", { class: "cat-list" }, rows.map(testingRow)) : empty.cloneNode(true),
    ),
  );

  const fromHash = () => (location.hash === "#testing" ? "testing" : "training");
  select(fromHash(), { updateHash: false });
  window.addEventListener("hashchange", () => select(fromHash(), { updateHash: false }));

  return [
    el("div", { role: "tablist", "aria-label": "Dashboard sections" }, tabButtons),
    panels,
  ];
}

function render(me) {
  const user = (me && me.user) || {};
  const rows = dashboardRows(me && me.progress);
  if (user.name) heading.textContent = `Welcome, ${user.name}`;
  clear(container);
  container.appendChild(certificateBanner(me || {}));
  for (const node of buildTabs(rows).flat()) container.appendChild(node);
}

async function load() {
  clear(container);
  container.appendChild(el("p", { class: "muted" }, "Loading your progress…"));
  const res = await api("GET", "/api/me", undefined, { onUnauthorized: toLogin });
  if (res.status === 401) return;
  if (!res.ok) {
    showError(container, errorText(res.status, res.data), load);
    return;
  }
  render(res.data);
}

load();
