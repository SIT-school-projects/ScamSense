// Certificate page: lists what is left, issues the certificate when eligible,
// or shows the held certificate. Requirements 2.2-2.5, 2.7, 2.8, 12.1-12.8.
// Held: a preview drawn like the PDF (frame, seal, name, categories, dates, code) plus
// actions. Not yet: a progress card per category next to a locked preview.

import { api, errorText } from "../lib/api.js";
import { t, plural, formatDate } from "../lib/i18n.js";
import { loginUrl } from "../lib/nav.js";
import { certificateState, notPassed } from "../lib/views.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { displayName } from "../main.js";

const container = document.getElementById("certificate");
const NS = "http://www.w3.org/2000/svg";
const DAY_MS = 24 * 60 * 60 * 1000;

function toLogin() {
  location.assign(loginUrl(location.pathname));
}

function dateText(value) {
  return value === null || value === undefined ? "" : formatDate(value);
}

function show(...nodes) {
  clear(container);
  for (const node of nodes) if (node) container.appendChild(node);
}

function entriesOf(progress) {
  return progress && Array.isArray(progress.categories) ? progress.categories : [];
}

// Small stroke icon (seal, lock, check, download, link, shield).
const ICONS = {
  seal: ["M12 3l2.2 1.6 2.7-.2.9 2.6 2.2 1.6-.9 2.6.9 2.6-2.2 1.6-.9 2.6-2.7-.2L12 19.4l-2.2-1.6-2.7.2-.9-2.6L4 13.8l.9-2.6L4 8.6l2.2-1.6.9-2.6 2.7.2z", "M9 11.6l2 2 4-4"],
  lock: ["M7 11V8a5 5 0 0 1 10 0v3", "M5 11h14v9H5z"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  download: ["M12 4v11", "M7 10.5l5 5 5-5", "M5 20h14"],
  link: ["M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1", "M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"],
  shield: ["M12 3l7 3v5c0 4.4-3 8.1-7 9.5C8 19.1 5 15.4 5 11V6z", "M9 12l2 2 4-4"],
};

function icon(name, size = 18) {
  const svg = document.createElementNS(NS, "svg");
  for (const [k, v] of Object.entries({
    viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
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

// The certificate drawn like the PDF. `locked` shows a faded preview with a lock.
function preview({ name, org, rows, issued, expires, code, locked }) {
  return el(
    "figure",
    { class: ["cert-preview", locked && "cert-preview--locked"], "aria-label": t("certpage.preview_label") },
    el(
      "div",
      { class: "cert-preview__frame" },
      el("span", { class: "cert-preview__seal" }, icon(locked ? "lock" : "seal", 30)),
      el("p", { class: "cert-preview__title" }, t("certpage.preview_title")),
      el("p", { class: "cert-preview__sub" }, t("certpage.preview_sub")),
      el("p", { class: "cert-preview__certifies" }, t("certpage.preview_certifies")),
      el("p", { class: "cert-preview__name" }, name || t("certpage.preview_name_placeholder")),
      org ? el("p", { class: "cert-preview__org" }, t("certpage.preview_of", { org })) : null,
      el("p", { class: "cert-preview__body" }, t("certpage.preview_body")),
      el(
        "ul",
        { class: "cert-preview__scores" },
        rows.map((r) =>
          el(
            "li",
            { class: ["cert-chip", r.passed && "cert-chip--passed"] },
            el("span", { class: "cert-chip__name" }, r.name),
            r.scoreText ? el("span", { class: "cert-chip__score" }, r.scoreText) : null,
          )),
      ),
      locked
        ? el("p", { class: "cert-preview__locked" }, icon("lock", 16), t("certpage.locked_note"))
        : el(
          "dl",
          { class: "cert-preview__meta" },
          el("div", {}, el("dt", {}, t("certpage.issued")), el("dd", {}, issued)),
          el("div", {}, el("dt", {}, t("certpage.expires")), el("dd", {}, expires)),
          el("div", {}, el("dt", {}, t("certpage.code")), el("dd", { class: "cert-preview__code" }, code)),
        ),
    ),
  );
}

function scoreText(entry) {
  if (!entry || entry.best_score === null || entry.best_score === undefined) return "";
  return t("certpage.score", { score: entry.best_score, total: entry.total });
}

function daysLeft(expiresAt) {
  const end = new Date(expiresAt).getTime();
  if (Number.isNaN(end)) return null;
  return Math.max(0, Math.ceil((end - Date.now()) / DAY_MS));
}

// Requirement 12.2
function renderIncomplete(me) {
  const progress = me.progress;
  const entries = entriesOf(progress);
  const todo = new Map(notPassed(progress).map((item) => [item.category, item.href]));
  const done = entries.filter((p) => p.passed).length;
  const total = entries.length;
  const pct = total ? Math.round((done / total) * 100) : 0;

  const rows = entries.map((p) => {
    const name = displayName(p.category);
    const href = todo.get(p.category);
    const toTraining = href && href.startsWith("/training");
    const status = p.passed ? t("certpage.status_passed") : toTraining ? t("certpage.status_training") : t("certpage.status_test");
    return el(
      "li",
      { class: ["cert-step", p.passed ? "cert-step--done" : "cert-step--todo"] },
      el("span", { class: "cert-step__icon" }, p.passed ? icon("check", 16) : el("span", { class: "cert-step__dot" })),
      el(
        "span",
        { class: "cert-step__text" },
        el("span", { class: "cert-step__name" }, name),
        el("span", { class: "cert-step__status" }, status),
      ),
      href
        ? el(
          "a",
          { class: "button cert-step__action", href },
          toTraining ? t("certpage.finish_training") : t("certpage.take_test"),
          el("span", { class: "visually-hidden" }, t("common.for_name", { name })),
        )
        : null,
    );
  });

  const user = me.user || {};
  show(
    el(
      "div",
      { class: "cert-layout" },
      el(
        "section",
        { class: "dash-card cert-progress", "aria-labelledby": "cert-progress-title" },
        el("h2", { id: "cert-progress-title", class: "dash-card__title" }, t("certpage.progress_title")),
        el("p", { class: "cert-progress__count" }, t("certpage.progress_count", { done, total })),
        el(
          "span",
          {
            class: ["progress-bar", `progress-bar--${pct}`],
            role: "progressbar",
            "aria-label": t("certpage.progress_title"),
            "aria-valuemin": "0",
            "aria-valuemax": "100",
            "aria-valuenow": String(pct),
          },
          el("span", { class: "progress-bar__fill", style: `width: ${pct}%` }),
        ),
        el("p", { class: "cert-progress__hint" }, t("certpage.pass_all")),
        rows.length ? el("ul", { class: "cert-steps" }, rows) : null,
      ),
      preview({
        name: user.name,
        org: user.org && user.org.name,
        rows: entries.map((p) => ({ name: displayName(p.category), passed: p.passed, scoreText: p.passed ? scoreText(p) : "" })),
        locked: true,
      }),
    ),
  );
}

async function copyLink(button, url) {
  let ok = false;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(url);
      ok = true;
    }
  } catch {
    ok = false;
  }
  const text = ok ? t("certpage.copied") : t("certpage.copy_failed", { url });
  button.lastChild.textContent = ok ? t("certpage.copied") : t("certpage.copy_link");
  announce(text);
  if (!ok) button.after(el("p", { class: "cert-link-text" }, url));
}

// Requirements 12.4-12.6
// The certificate has no scores, so each category's best score comes from progress.
function renderCertificate(cert, me) {
  const code = String(cert.cert_code || "");
  const expires = dateText(cert.expires_at);
  const categories = Array.isArray(cert.categories) ? cert.categories : [];
  const byCategory = Object.fromEntries(entriesOf(me.progress).map((p) => [p.category, p]));
  const user = me.user || {};
  const left = daysLeft(cert.expires_at);
  const verifyPath = `/verify/${encodeURIComponent(code)}`;
  const verifyUrl = `${location.origin || ""}${verifyPath}`;

  const copy = el(
    "button",
    { type: "button", class: "button button--secondary cert-action", on: { click: () => copyLink(copy, verifyUrl) } },
    icon("link"),
    el("span", {}, t("certpage.copy_link")),
  );

  show(
    el(
      "div",
      { class: "cert-banner", role: "status" },
      el("span", { class: "cert-banner__icon" }, icon("shield", 22)),
      el(
        "span",
        { class: "cert-banner__text" },
        el("strong", {}, t("certpage.ready")),
        el(
          "span",
          {},
          t("certpage.valid_until", { date: expires }),
          left !== null ? ` · ${plural("certpage.days_left", left)}` : "",
        ),
      ),
    ),
    el(
      "div",
      { class: "cert-layout cert-layout--held" },
      preview({
        name: user.name,
        org: user.org && user.org.name,
        rows: categories.map((cat) => ({ name: displayName(cat), passed: true, scoreText: scoreText(byCategory[cat]) })),
        issued: dateText(cert.issued_at),
        expires,
        code,
        locked: false,
      }),
      el(
        "section",
        { class: "dash-card cert-side", "aria-labelledby": "cert-actions-title" },
        el("h2", { id: "cert-actions-title", class: "dash-card__title" }, t("certpage.actions_title")),
        el(
          "div",
          { class: "cert-actions" },
          el(
            "a",
            { class: "button cert-action cert-action--primary", href: `/api/certificates/${encodeURIComponent(code)}/pdf`, download: "" },
            icon("download"),
            el("span", {}, t("certpage.download")),
          ),
          el(
            "a",
            { class: "button button--secondary cert-action", href: verifyPath },
            icon("shield"),
            el("span", {}, t("certpage.verify")),
          ),
          copy,
        ),
        el("p", { class: "cert-side__note" }, t("certpage.pdf_note")),
        el("h3", { class: "cert-side__subtitle" }, t("certpage.code")),
        el("p", {}, el("span", { class: "code-box" }, code)),
        el("p", { class: "notice cert-side__expiry" }, t("certpage.expiry_notice", { date: expires })),
      ),
    ),
  );
  announce(t("certpage.ready_announce"));
}

// Requirements 12.3, 12.7
async function issue(me) {
  show(el("p", { class: "muted" }, t("certpage.issuing")));
  const res = await api("POST", "/api/certificates/issue", undefined, { onUnauthorized: toLogin });
  if (res.status === 401) return;
  if (res.ok && res.data) {
    renderCertificate(res.data, me);
    return;
  }
  if (res.status === 403) {
    const text = t("certpage.need_all");
    show(
      el("div", { class: "notice", role: "alert" }, el("p", {}, text)),
      el("a", { href: "/dashboard" }, t("common.back_to_dashboard")),
    );
    announce(text);
    return;
  }
  const retryable = res.status === 0 || res.status >= 500;
  showError(container, errorText(res.status, res.data), retryable ? () => issue(me) : undefined);
}

// Requirement 12.1
async function load() {
  show(el("p", { class: "muted" }, t("cert.loading")));
  const res = await api("GET", "/api/me", undefined, { onUnauthorized: toLogin });
  if (res.status === 401) return;
  if (!res.ok || !res.data) {
    const retryable = res.status === 0 || res.status >= 500 || res.ok;
    showError(container, errorText(res.status, res.data), retryable ? load : undefined);
    return;
  }
  const me = res.data;
  const state = certificateState(me);
  if (state === "held") renderCertificate(me.certificate, me);
  else if (state === "eligible") issue(me);
  else renderIncomplete(me);
}

load();
