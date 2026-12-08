// Learner dashboard: Training and Testing tabs plus the certificate banner.
// Requirements 2.2, 2.4, 2.7, 2.8, 8.1–8.11.

import { api, errorText } from "../lib/api.js";
import { t, formatDate } from "../lib/i18n.js";
import { loginUrl } from "../lib/nav.js";
import { dashboardRows, certificateState } from "../lib/views.js";
import { el, clear, showError } from "../ui/dom.js";
import { displayName } from "../main.js";

const TABS = [
  { id: "training", label: () => t("dash.tab_training") },
  { id: "testing", label: () => t("dash.tab_testing") },
];

const container = document.getElementById("dashboard");
const heading = document.getElementById("dashboard-heading");

function toLogin() {
  location.assign(loginUrl(location.pathname + location.hash));
}

function dateText(value) {
  return value === null || value === undefined ? "" : formatDate(value);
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
    row.trainingDone ? badge(t("dash.completed"), "ok") : badge(t("dash.not_started"), "warn"),
    el(
      "a",
      { class: "button", href: `/training/${encodeURIComponent(row.category)}` },
      row.trainingDone ? t("dash.review_training") : t("dash.start_training"),
      el("span", { class: "visually-hidden" }, t("common.for_name", { name })),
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
      badge(t("dash.locked"), "warn"),
      el("span", { class: "muted" }, t("dash.unlock_hint")),
      el(
        "a",
        { class: "button button--secondary", href: `/training/${encodeURIComponent(row.category)}` },
        t("dash.go_training"),
        el("span", { class: "visually-hidden" }, t("common.for_name", { name })),
      ),
    );
  }
  const attempted = row.attempted;
  return el(
    "li",
    { class: "cat-row" },
    el("span", { class: "cat-row__name" }, name),
    el("span", {}, t("dash.best_score", { score: row.bestScoreText })),
    row.passed ? badge(t("dash.passed"), "ok") : badge(t("dash.not_passed"), "bad"),
    el(
      "a",
      { class: "button", href: `/test/${encodeURIComponent(row.category)}` },
      attempted ? t("dash.retake") : t("dash.take_test"),
      el("span", { class: "visually-hidden" }, t("common.for_name", { name })),
    ),
  );
}

function certificateBanner(me) {
  const state = certificateState(me);
  if (state === "held") {
    return el(
      "div",
      { class: "success-box" },
      el("p", {}, t("dash.cert_valid", { date: dateText(me.certificate.expires_at) })),
      el("a", { href: "/certificate" }, t("dash.view_cert")),
    );
  }
  if (state === "eligible") {
    return el(
      "div",
      { class: "success-box" },
      el("p", {}, t("dash.all_passed")),
      el("a", { class: "button", href: "/certificate" }, t("dash.get_cert")),
    );
  }
  return el("p", { class: "muted" }, t("dash.pass_all"));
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
      tab.label(),
    );
    tabButtons.push(button);
  });

  const empty = el("p", { class: "muted" }, t("dash.no_categories"));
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
    el("div", { role: "tablist", "aria-label": t("dash.tabs_label") }, tabButtons),
    panels,
  ];
}

function render(me) {
  const user = (me && me.user) || {};
  const rows = dashboardRows(me && me.progress);
  if (user.name) heading.textContent = t("dash.welcome", { name: user.name });
  clear(container);
  container.appendChild(certificateBanner(me || {}));
  for (const node of buildTabs(rows).flat()) container.appendChild(node);
}

async function load() {
  clear(container);
  container.appendChild(el("p", { class: "muted" }, t("dashboard.loading")));
  const res = await api("GET", "/api/me", undefined, { onUnauthorized: toLogin });
  if (res.status === 401) return;
  if (!res.ok) {
    showError(container, errorText(res.status, res.data), load);
    return;
  }
  render(res.data);
}

load();
