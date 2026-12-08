// Learner dashboard: progress summary, charts, and Training/Testing tabs of
// activity cards. Requirements 4.6, 4.9-4.13, 5.1-5.13. Data: GET /api/me only.

import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { certificateState } from "../lib/views.js";
import {
  categoryPercent,
  summaryStats,
  barHeightPercent,
  groupActivities,
  filterActivities,
  certificateCardText,
  PASS_MARK,
} from "../lib/dash.js";
import { el, clear, showError, announce } from "../ui/dom.js";
import { activityCard } from "../ui/cards.js";
import { displayName } from "../main.js";

const TABS = [
  { id: "training", label: "Training", kind: "training" },
  { id: "testing", label: "Testing", kind: "test" },
];

const NS = "http://www.w3.org/2000/svg";
const ICONS = {
  book: ["M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z", "M4 5v16"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  repeat: ["M17 2l4 4-4 4", "M3 11V9a3 3 0 0 1 3-3h15", "M7 22l-4-4 4-4", "M21 13v2a3 3 0 0 1-3 3H3"],
  award: ["M12 15a6 6 0 1 0 0-12 6 6 0 0 0 0 12z", "M8.5 14L7 22l5-3 5 3-1.5-8"],
};

const container = document.getElementById("dashboard");
const heading = document.getElementById("dashboard-heading");
const searchInput = document.getElementById("dash-search");
const sidebarCard = document.getElementById("sidebar-card");

let query = "";
let panelFillers = [];

function svgIcon(name) {
  const svg = document.createElementNS(NS, "svg");
  for (const [k, v] of Object.entries({
    viewBox: "0 0 24 24", width: 18, height: 18, fill: "none", stroke: "currentColor",
    "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round",
    "aria-hidden": "true", focusable: "false",
  })) svg.setAttribute(k, String(v));
  for (const d of ICONS[name]) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d);
    svg.appendChild(p);
  }
  return svg;
}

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

function certExpires(me) {
  return me.certificate ? formatDate(me.certificate.expires_at) : "";
}

function fillSidebarCard(me) {
  if (!sidebarCard) return;
  const state = certificateState(me);
  clear(sidebarCard);
  sidebarCard.appendChild(el("h2", { class: "sidebar-card__title" }, "Your certificate"));
  sidebarCard.appendChild(el("p", { class: "sidebar-card__text" }, certificateCardText(state, certExpires(me))));
  sidebarCard.appendChild(
    el("a", { class: "sidebar-card__button", href: "/certificate" }, state === "held" ? "View certificate" : "Open certificate"),
  );
}

function statTile(color, iconName, value, label, caption) {
  return el(
    "li",
    { class: ["stat-tile", `stat-tile--${color}`] },
    el("span", { class: "stat-tile__icon" }, svgIcon(iconName)),
    el("span", { class: "stat-tile__value" }, value),
    el("span", { class: "stat-tile__label" }, label),
    el("span", { class: "stat-tile__caption" }, caption),
  );
}

function summaryPanel(me, list) {
  const s = summaryStats(list);
  const held = certificateState(me) === "held";
  return el(
    "section",
    { class: "dash-card dash-summary", "aria-labelledby": "summary-title" },
    el("div", { class: "dash-card__head" },
      el("h2", { id: "summary-title", class: "dash-card__title" }, "Your progress"),
      el("p", { class: "dash-card__sub" }, "Summary"),
    ),
    el(
      "ul",
      { class: "stat-tiles" },
      statTile("pink", "book", `${s.trainingDone} / ${s.total}`, "Training done", "Categories studied"),
      statTile("orange", "check", `${s.testsPassed} / ${s.total}`, "Tests passed", `Pass mark ${PASS_MARK}/5`),
      statTile("green", "repeat", String(s.attempts), "Attempts", "Across all tests"),
      statTile(
        "purple",
        "award",
        held ? `Valid until ${certExpires(me)}` : "Not yet",
        "Certificate",
        held ? "Certificate held" : "Pass every category",
      ),
    ),
  );
}

function progressCard(list) {
  const rows = list.map((r, i) => {
    const pct = categoryPercent(r);
    const name = displayName(r.category);
    return el(
      "li",
      { class: "progress-row" },
      el("span", { class: "progress-row__index", "aria-hidden": "true" }, String(i + 1)),
      el("span", { class: "progress-row__name" }, name),
      el(
        "span",
        {
          class: ["progress-bar", `progress-bar--${pct}`],
          role: "progressbar",
          "aria-label": `${name} progress`,
          "aria-valuemin": "0",
          "aria-valuemax": "100",
          "aria-valuenow": String(pct),
          "aria-valuetext": `${pct}%`,
        },
        el("span", { class: "progress-bar__fill", style: `width: ${pct}%` }),
      ),
      el("span", { class: ["pill", `pill--${pct}`] }, `${pct}%`),
    );
  });
  return el(
    "section",
    { class: "dash-card", "aria-labelledby": "catprog-title" },
    el("h2", { id: "catprog-title", class: "dash-card__title" }, "Category progress"),
    rows.length ? el("ul", { class: "progress-list" }, rows) : el("p", { class: "muted" }, "No categories are available yet."),
  );
}

function scoresCard(list) {
  const cols = list.map((r) => {
    const name = displayName(r.category);
    const total = r.total ?? 5;
    const h = barHeightPercent(r.best_score, total);
    const valueText = h === null ? "Not attempted" : `${r.best_score}/${total}`;
    const bar = el("span", { class: ["score-bar", h !== null && r.best_score >= PASS_MARK && "score-bar--pass"] });
    bar.style.height = `${h ?? 0}%`;
    return el(
      "li",
      { class: "score-col" },
      el("span", { class: "score-col__plot" }, bar),
      el("span", { class: ["score-col__value", h === null && "score-col__value--none"] }, valueText),
      el("span", { class: "score-col__name" }, name),
    );
  });
  const line = el(
    "span",
    { class: "score-passline" },
    el("span", { class: "score-passline__label" }, `Pass mark ${PASS_MARK}/5`),
  );
  line.style.setProperty("--pass-ratio", String(PASS_MARK / 5));
  return el(
    "section",
    { class: "dash-card", "aria-labelledby": "scores-title" },
    el("h2", { id: "scores-title", class: "dash-card__title" }, "Best scores"),
    cols.length
      ? el("div", { class: "score-chart" }, line, el("ul", { class: "score-cols" }, cols))
      : el("p", { class: "muted" }, "No categories are available yet."),
  );
}

function section(title, cards) {
  return el(
    "section",
    { class: "card-section" },
    el("h3", { class: "card-section__title" }, title, el("span", { class: "card-section__count" }, String(cards.length))),
    el("div", { class: "card-grid" }, cards.map((c) => activityCard(c, displayName))),
  );
}

function buildTabs(list) {
  const tabButtons = [];
  const panels = [];
  panelFillers = [];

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
    tabButtons.push(
      el(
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
      ),
    );
    const panel = el("div", {
      role: "tabpanel",
      id: `panel-${tab.id}`,
      "aria-labelledby": `tab-${tab.id}`,
      tabindex: "0",
    });
    panels.push(panel);
    panelFillers.push(() => {
      const groups = groupActivities(list, tab.kind);
      const todo = filterActivities(groups.todo, query);
      const done = filterActivities(groups.done, query);
      clear(panel);
      if (!list.length) {
        panel.appendChild(el("p", { class: "muted" }, "No categories are available yet."));
      } else if (!todo.length && !done.length) {
        panel.appendChild(el("p", { class: "muted dash-empty" }, "No matches"));
      } else {
        if (todo.length) panel.appendChild(section("To do", todo));
        if (done.length) panel.appendChild(section("Completed", done));
      }
    });
  });
  panelFillers.forEach((fill) => fill());

  const fromHash = () => (location.hash === "#testing" ? "testing" : "training");
  select(fromHash(), { updateHash: false });
  window.addEventListener("hashchange", () => select(fromHash(), { updateHash: false }));

  return el(
    "section",
    { class: "dash-card dash-activities" },
    el("div", { role: "tablist", "aria-label": "Dashboard sections" }, tabButtons),
    panels,
  );
}

function render(me) {
  const user = (me && me.user) || {};
  const data = me || {};
  const progress = data.progress;
  const list = progress && Array.isArray(progress.categories) ? progress.categories : [];
  if (user.name) heading.textContent = `Welcome, ${user.name}`;
  fillSidebarCard(data);
  clear(container);
  container.appendChild(summaryPanel(data, list));
  container.appendChild(el("div", { class: "dash-charts" }, progressCard(list), scoresCard(list)));
  container.appendChild(buildTabs(list));
}

if (searchInput) {
  searchInput.addEventListener("input", () => {
    query = searchInput.value;
    panelFillers.forEach((fill) => fill());
    if (query.trim() && document.querySelector(".dash-empty")) announce("No matches");
  });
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
