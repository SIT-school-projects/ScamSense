// Result_Page: score, then the review drawn as the category's app (one
// read-only Conversation per question) with report forms (Requirements 11.1–11.13,
// app-designs Requirement 6).
import { api, errorText } from "../lib/api.js";
import { formatDate, t } from "../lib/i18n.js";
import { appKind } from "../lib/apps.js";
import { loginUrl } from "../lib/nav.js";
import { allPassed, resultView } from "../lib/views.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { createShell } from "../ui/apps.js";
import { applyDevice } from "../ui/device.js";
import { displayName } from "../main.js";

const REASON_MAX = 500;

const main = document.getElementById("main");
const root = document.getElementById("result-root");
const heading = document.getElementById("result-heading");
const attemptId = main ? main.dataset.attemptId : "";

const onUnauthorized = () => location.assign(loginUrl(location.pathname));

function messageWithDashboardLink(text) {
  clear(root);
  root.appendChild(
    el(
      "div",
      { class: "notice", role: "alert" },
      el("p", {}, text),
      el("p", {}, el("a", { href: "/dashboard" }, t("common.back_to_dashboard"))),
    ),
  );
  announce(text);
}

function reportForm(item, index) {
  const textareaId = `report-reason-${index}`;
  const messageId = `report-message-${index}`;
  const textarea = el("textarea", {
    id: textareaId,
    name: "reason",
    maxlength: String(REASON_MAX),
    rows: "3",
    "aria-describedby": messageId,
  });
  const send = el("button", { type: "submit", disabled: true }, t("resultpage.send"));
  const message = el("p", { id: messageId, class: "form-message", "aria-live": "polite" });
  let sent = false;

  textarea.addEventListener("input", () => {
    send.disabled = sent || textarea.value.trim() === "";
  });

  const form = el(
    "form",
    { class: "stack", novalidate: true },
    el(
      "div",
      { class: "field" },
      el("label", { for: textareaId }, t("resultpage.report_label")),
      textarea,
    ),
    el("div", { class: "actions" }, send),
    message,
  );

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const reason = textarea.value.trim();
    if (sent || reason === "") return;
    send.disabled = true;
    message.textContent = "";
    const { ok, status, data } = await api(
      "POST",
      `/api/questions/${encodeURIComponent(item.id)}/report`,
      { reason },
      { onUnauthorized },
    );
    if (ok) {
      sent = true;
      textarea.disabled = true;
      send.disabled = true;
      const sentText = t("resultpage.report_sent");
      message.textContent = sentText;
      announce(sentText);
      return;
    }
    // 4xx shows the API's detail; network/5xx shows generic text. The form stays usable.
    const text = errorText(status, data);
    message.textContent = text;
    announce(text);
    send.disabled = textarea.value.trim() === "";
  });

  return el(
    "details",
    { class: "report" },
    el("summary", {}, t("resultpage.report_summary")),
    form,
  );
}

// "Based on a real scam reported by <source> on <date>" with a link to the official advisory.
// Only shown after the answer, when the question followed a stored advisory.
function sourceNote(source) {
  if (!source || typeof source.advisory_url !== "string" || !/^https?:\/\//i.test(source.advisory_url)) return null;
  const host = String(source.source_host || "");
  const note = source.published_date
    ? t("trending.note", { source: host, date: formatDate(source.published_date) })
    : t("trending.note_nodate", { source: host });
  return el(
    "p",
    { class: "muted trending-note" },
    note,
    " ",
    el("a", { href: source.advisory_url, target: "_blank", rel: "noopener noreferrer" }, t("trending.link")),
  );
}

function optionText(item, index) {
  const options = Array.isArray(item.options) ? item.options : [];
  return Number.isInteger(index) && index >= 0 && index < options.length ? String(options[index]) : null;
}

// One read-only Conversation per review item (Requirements 6.2, 6.3).
function addReviewConversation(shell, item, view, index) {
  const id = `r${index}`;
  const correct = view.correct;
  const domain = item.official_domain || "";
  const sender = String(item.brand_name ?? "").trim() || t("resultpage.unknown_sender");
  const flags = Array.isArray(item.red_flags) ? item.red_flags : [];

  const thread = shell.addConversation({
    id,
    name: sender,
    description: domain ? t("question.official_domain", { domain }) : "",
    preview: `${t("resultpage.question_n", { n: index + 1 })} · ${view.label}`,
  });
  shell.setState(id, { answered: correct ? "correct" : "incorrect" });

  thread.incoming(item, {
    from: sender,
    address: domain ? `noreply@${domain}` : undefined,
  });
  thread.outgoing(optionText(item, item.chosen) ?? t("resultpage.no_answer"));
  thread.note(
    el(
      "div",
      { class: "feedback stack" },
      el(
        "p",
        {},
        el("span", { class: ["status", correct ? "status--ok" : "status--bad"] }, view.label),
        ` · ${t("resultpage.question_n", { n: index + 1 })}`,
      ),
      el("p", {}, el("strong", {}, t("resultpage.correct_answer")), optionText(item, item.correct_index) ?? ""),
      el("p", {}, el("strong", {}, t("resultpage.why")), item.explanation ?? ""),
      sourceNote(item.source),
      flags.length > 0
        ? [
            el("h3", {}, t("resultpage.red_flags")),
            el("ul", {}, flags.map((flag) => el("li", {}, flag))),
          ]
        : null,
    ),
  );
  thread.compose(reportForm(item, index));
}

function render(result, everyPassed) {
  const view = resultView(result, everyPassed);
  const name = displayName(result.category);
  const headingText = t("resultpage.heading", { name });
  if (heading) heading.textContent = headingText;
  document.title = t("resultpage.doc_title", { heading: headingText, brand: t("brand.name") });

  const links = [];
  if (view.retake) {
    links.push(el("a", { class: "button", href: `/test/${encodeURIComponent(result.category)}` }, t("resultpage.retake")));
  }
  if (view.dashboardLink) {
    links.push(el("a", { class: "button button--secondary", href: "/dashboard#testing" }, t("common.back_to_dashboard")));
  }
  if (view.certificateLink) {
    links.push(el("a", { class: "button", href: "/certificate" }, t("resultpage.get_cert")));
  }

  const review = Array.isArray(result.review) ? result.review : [];

  clear(root);
  root.appendChild(
    el(
      "section",
      { class: "stack", "aria-labelledby": "score-heading" },
      el("h2", { id: "score-heading" }, t("resultpage.score_h")),
      el(
        "p",
        { class: "score" },
        el("strong", {}, view.scoreText),
        " ",
        el("span", { class: ["status", view.passed ? "status--ok" : "status--bad"] }, view.label),
      ),
      el("p", { class: "muted" }, t("resultpage.pass_mark", { mark: result.pass_mark, total: result.total })),
      links.length > 0 ? el("div", { class: "actions" }, links) : null,
    ),
  );
  const shell = createShell({ kind: appKind(result.category), title: t("resultpage.review_title", { name }) });
  review.forEach((item, i) => addReviewConversation(shell, item, view.items[i], i));
  if (review.length > 0) shell.open("r0");
  root.appendChild(
    el(
      "section",
      { class: "stack", "aria-labelledby": "review-heading" },
      el("h2", { id: "review-heading" }, t("resultpage.review_h")),
      review.length > 0 ? shell.root : el("p", { class: "muted" }, t("resultpage.no_review")),
    ),
  );

  announce(t("resultpage.announce", { heading: headingText, score: view.scoreText, label: view.label }));
}

async function load() {
  if (!root) return;
  clear(root);
  root.appendChild(el("p", { class: "muted" }, t("result.loading")));
  const { ok, status, data } = await api(
    "GET",
    `/api/tests/${encodeURIComponent(attemptId)}/result`,
    undefined,
    { onUnauthorized },
  );
  if (ok && data) {
    // The result has no all-categories flag; ask progress only after a pass.
    let everyPassed = false;
    if (data.passed) {
      const progress = await api("GET", "/api/progress", undefined, { onUnauthorized });
      everyPassed = progress.ok && allPassed(progress.data);
    }
    applyDevice(data.category);
    render(data, everyPassed);
    return;
  }
  if (status === 401) return; // redirecting to login
  if (status === 409) {
    messageWithDashboardLink(t("resultpage.not_finished"));
    return;
  }
  if (status === 403 || status === 404) {
    messageWithDashboardLink(t("resultpage.not_found"));
    return;
  }
  if (status >= 400 && status < 500) {
    messageWithDashboardLink(errorText(status, data));
    return;
  }
  showError(root, errorText(status, data), load);
}

load();
