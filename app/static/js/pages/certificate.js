// Certificate page: lists what is left, issues the certificate when eligible,
// or shows the held certificate. Requirements 2.2–2.5, 2.7, 2.8, 12.1–12.8.

import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { certificateState, notPassed } from "../lib/views.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { displayName } from "../main.js";

const container = document.getElementById("certificate");

function toLogin() {
  location.assign(loginUrl(location.pathname));
}

function formatDate(value) {
  if (value === null || value === undefined) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function show(...nodes) {
  clear(container);
  for (const node of nodes) if (node) container.appendChild(node);
}

// Requirement 12.2
function renderIncomplete(progress) {
  const items = notPassed(progress).map((item) => {
    const name = displayName(item.category);
    const toTraining = item.href.startsWith("/training");
    return el(
      "li",
      { class: "cat-row" },
      el("span", { class: "cat-row__name" }, name),
      el(
        "a",
        { class: "button", href: item.href },
        toTraining ? "Finish training" : "Take test",
        el("span", { class: "visually-hidden" }, `: ${name}`),
      ),
    );
  });
  // The page <h1> already reads "Your certificate".
  show(
    el("p", {}, "Pass every category to get your certificate."),
    items.length ? el("ul", { class: "cat-list" }, items) : null,
  );
}

// Requirements 12.4–12.6
// The certificate has no scores, so each category's best score comes from progress.
function renderCertificate(cert, progress) {
  const code = String(cert.cert_code || "");
  const expires = formatDate(cert.expires_at);
  const categories = Array.isArray(cert.categories) ? cert.categories : [];
  const entries = progress && Array.isArray(progress.categories) ? progress.categories : [];
  const scores = Object.fromEntries(entries.map((p) => [p.category, p.best_score]));

  show(
    el("div", { class: "success-box" }, el("p", {}, "Your certificate of training completion is ready.")),
    el("h2", {}, "Certificate code"),
    el("p", {}, el("span", { class: "code-box" }, code)),
    el(
      "dl",
      {},
      el("dt", {}, "Issued"),
      el("dd", {}, formatDate(cert.issued_at)),
      el("dt", {}, "Expires"),
      el("dd", {}, expires),
    ),
    el("h2", {}, "Completed categories"),
    el(
      "ul",
      {},
      categories.map((cat) => {
        const score = scores[cat];
        const text = score === null || score === undefined ? "" : `: best score ${score} / 5`;
        return el("li", {}, `${displayName(cat)}${text}`);
      }),
    ),
    el(
      "p",
      { class: "actions" },
      el(
        "a",
        { class: "button", href: `/api/certificates/${encodeURIComponent(code)}/pdf`, download: "" },
        "Download PDF",
      ),
      el(
        "a",
        { class: "button button--secondary", href: `/verify/${encodeURIComponent(code)}` },
        "Open verification page",
      ),
    ),
    el(
      "p",
      { class: "notice" },
      `After ${expires}, this certificate expires. To get a new one you must redo the training and pass every category again.`,
    ),
  );
  announce("Your certificate is ready.");
}

// Requirements 12.3, 12.7
async function issue(progress) {
  show(el("p", { class: "muted" }, "Issuing your certificate…"));
  const res = await api("POST", "/api/certificates/issue", undefined, { onUnauthorized: toLogin });
  if (res.status === 401) return;
  if (res.ok && res.data) {
    renderCertificate(res.data, progress);
    return;
  }
  if (res.status === 403) {
    const text = "All categories must be passed first.";
    show(
      el("div", { class: "notice", role: "alert" }, el("p", {}, text)),
      el("a", { href: "/dashboard" }, "Back to dashboard"),
    );
    announce(text);
    return;
  }
  const retryable = res.status === 0 || res.status >= 500;
  showError(container, errorText(res.status, res.data), retryable ? () => issue(progress) : undefined);
}

// Requirement 12.1
async function load() {
  show(el("p", { class: "muted" }, "Loading your certificate…"));
  const res = await api("GET", "/api/me", undefined, { onUnauthorized: toLogin });
  if (res.status === 401) return;
  if (!res.ok || !res.data) {
    const retryable = res.status === 0 || res.status >= 500 || res.ok;
    showError(container, errorText(res.status, res.data), retryable ? load : undefined);
    return;
  }
  const me = res.data;
  const state = certificateState(me);
  if (state === "held") renderCertificate(me.certificate, me.progress);
  else if (state === "eligible") issue(me.progress);
  else renderIncomplete(me.progress);
}

load();
