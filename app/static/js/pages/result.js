// Result_Page: score, then the review drawn as the category's app (one
// read-only Conversation per question) with report forms (Requirements 11.1–11.13,
// app-designs Requirement 6).
import { api, errorText } from "../lib/api.js";
import { appKind } from "../lib/apps.js";
import { loginUrl } from "../lib/nav.js";
import { allPassed, resultView } from "../lib/views.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { createShell } from "../ui/apps.js";
import { applyDevice } from "../ui/device.js";
import { displayName } from "../main.js";

const REPORT_SENT_TEXT = "Thanks, your report was sent.";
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
      el("p", {}, el("a", { href: "/dashboard" }, "Back to dashboard")),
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
  const send = el("button", { type: "submit", disabled: true }, "Send");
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
      el("label", { for: textareaId }, "What is wrong with this question?"),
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
      message.textContent = REPORT_SENT_TEXT;
      announce(REPORT_SENT_TEXT);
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
    el("summary", {}, "Report this question"),
    form,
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
  const sender = String(item.brand_name ?? "").trim() || "Unknown sender";
  const flags = Array.isArray(item.red_flags) ? item.red_flags : [];

  const thread = shell.addConversation({
    id,
    name: sender,
    description: domain ? `Official domain: ${domain}` : "",
    preview: `Question ${index + 1} · ${view.label}`,
  });
  shell.setState(id, { answered: correct ? "correct" : "incorrect" });

  thread.incoming(item, {
    from: sender,
    address: domain ? `noreply@${domain}` : undefined,
  });
  thread.outgoing(optionText(item, item.chosen) ?? "No answer");
  thread.note(
    el(
      "div",
      { class: "feedback stack" },
      el(
        "p",
        {},
        el("span", { class: ["status", correct ? "status--ok" : "status--bad"] }, view.label),
        ` · Question ${index + 1}`,
      ),
      el("p", {}, el("strong", {}, "Correct answer: "), optionText(item, item.correct_index) ?? ""),
      el("p", {}, el("strong", {}, "Why: "), item.explanation ?? ""),
      flags.length > 0
        ? [
            el("h3", {}, "Red flags"),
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
  const headingText = `${name} test result`;
  if (heading) heading.textContent = headingText;
  document.title = `${headingText} · ScamSense`;

  const links = [];
  if (view.retake) {
    links.push(el("a", { class: "button", href: `/test/${encodeURIComponent(result.category)}` }, "Retake test"));
  }
  if (view.dashboardLink) {
    links.push(el("a", { class: "button button--secondary", href: "/dashboard#testing" }, "Back to dashboard"));
  }
  if (view.certificateLink) {
    links.push(el("a", { class: "button", href: "/certificate" }, "Get your certificate"));
  }

  const review = Array.isArray(result.review) ? result.review : [];

  clear(root);
  root.appendChild(
    el(
      "section",
      { class: "stack", "aria-labelledby": "score-heading" },
      el("h2", { id: "score-heading" }, "Your score"),
      el(
        "p",
        { class: "score" },
        el("strong", {}, view.scoreText),
        " ",
        el("span", { class: ["status", view.label === "PASSED" ? "status--ok" : "status--bad"] }, view.label),
      ),
      el("p", { class: "muted" }, `Pass mark: ${result.pass_mark} out of ${result.total} correct.`),
      links.length > 0 ? el("div", { class: "actions" }, links) : null,
    ),
  );
  const shell = createShell({ kind: appKind(result.category), title: `${name} review` });
  review.forEach((item, i) => addReviewConversation(shell, item, view.items[i], i));
  if (review.length > 0) shell.open("r0");
  root.appendChild(
    el(
      "section",
      { class: "stack", "aria-labelledby": "review-heading" },
      el("h2", { id: "review-heading" }, "Review"),
      review.length > 0 ? shell.root : el("p", { class: "muted" }, "No questions to review."),
    ),
  );

  announce(`${headingText}: ${view.scoreText}, ${view.label}`);
}

async function load() {
  if (!root) return;
  clear(root);
  root.appendChild(el("p", { class: "muted" }, "Loading your result…"));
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
    messageWithDashboardLink("This test is not finished yet");
    return;
  }
  if (status === 403 || status === 404) {
    messageWithDashboardLink("Result not found");
    return;
  }
  if (status >= 400 && status < 500) {
    messageWithDashboardLink(errorText(status, data));
    return;
  }
  showError(root, errorText(status, data), load);
}

load();
