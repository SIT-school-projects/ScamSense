// Training_Page: lesson, examples and the mini-question (Requirements 9.1–9.9).
import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { displayName } from "../main.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { questionCard } from "../ui/question.js";

const main = document.getElementById("main");
const root = document.getElementById("training-root");
const category = (main && main.dataset.category) || "";
const name = displayName(category);
const opts = { onUnauthorized: () => location.assign(loginUrl(location.pathname)) };

function isRetryable(status) {
  return status === 0 || status >= 500;
}

// "Training completed" status plus the link to this category's test.
function completedBlock() {
  return el(
    "div",
    { class: "actions" },
    el("span", { class: "status status--ok" }, "Training completed"),
    el("a", { href: `/test/${encodeURIComponent(category)}` }, `Take the ${name} test`),
  );
}

// Lesson section: {heading, body}. Blank lines in body split paragraphs.
// Each section is a lesson-card that enters with the rise animation.
function renderSection(section) {
  const block = el("section", { class: ["lesson-card", "stack"] }, el("h2", {}, section.heading ?? ""));
  const paragraphs = String(section.body ?? "").split(/\n\s*\n/).filter((p) => p.trim());
  for (const para of paragraphs) block.appendChild(el("p", {}, para.trim()));
  return block;
}

// Examples: [{message_text, verdict, why, brand_name?, official_domain?}].
function renderExamples(examples) {
  const block = el("section", { class: "stack" }, el("h2", {}, "Examples"));
  for (const example of examples) {
    block.appendChild(questionCard(example, { selectable: false, category }));
    const verdict = example.verdict === "legit" ? "Legitimate" : example.verdict === "scam" ? "Scam" : "";
    const kind = example.verdict === "legit" ? "status--ok" : "status--bad";
    block.appendChild(
      el(
        "p",
        {},
        verdict ? el("span", { class: `status ${kind}` }, verdict) : null,
        verdict && example.why ? " " : null,
        example.why ?? "",
      ),
    );
  }
  return block;
}

function renderMiniQuestion(mini) {
  const submit = el("button", { type: "submit", disabled: true }, "Submit answer");
  const feedback = el("div", { class: "training-feedback" });
  const card = questionCard(mini, {
    name: "mini",
    selectable: true,
    legend: "Is this message a scam or legitimate?",
    category,
  });
  const form = el("form", { class: "stack", novalidate: true }, card, el("div", { class: "actions" }, submit), feedback);

  const radios = () => Array.from(form.querySelectorAll('input[name="mini"]'));
  const selected = () => radios().find((r) => r.checked);

  form.addEventListener("change", () => {
    submit.disabled = !selected();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const choice = selected();
    if (!choice || submit.disabled) return;
    submit.disabled = true;
    clear(feedback);

    const { ok, status, data } = await api(
      "POST",
      `/api/training/${encodeURIComponent(category)}/answer`,
      { choice: Number(choice.value) },
      opts,
    );

    if (!ok) {
      if (status === 401) return;
      const text = errorText(status, data);
      if (isRetryable(status)) {
        showError(feedback, text, () => form.requestSubmit());
      } else {
        feedback.appendChild(el("p", { class: "error-box", role: "alert" }, text));
        announce(text);
      }
      submit.disabled = !selected();
      return;
    }

    const explanation = data && data.explanation ? data.explanation : "";
    if (data && data.correct === true) {
      feedback.appendChild(
        el("div", { class: "success-box stack" }, el("p", {}, el("strong", {}, "Correct!")), el("p", {}, explanation), completedBlock()),
      );
      announce(`Correct! ${explanation} Training completed.`);
      submit.disabled = !selected();
    } else {
      feedback.appendChild(
        el("div", { class: "notice stack" }, el("p", {}, el("strong", {}, "Not quite.")), el("p", {}, explanation)),
      );
      announce(`Not quite. ${explanation}`);
      for (const r of radios()) r.checked = false;
      submit.disabled = true;
      const first = radios()[0];
      if (first) first.focus();
    }
  });

  return el("section", { class: "stack" }, el("h2", {}, "Check your understanding"), form);
}

function render(data) {
  clear(root);
  root.appendChild(el("h1", {}, data.title || name));
  if (data.completed === true) root.appendChild(completedBlock());
  for (const section of data.lesson || []) root.appendChild(renderSection(section));
  if (Array.isArray(data.examples) && data.examples.length) root.appendChild(renderExamples(data.examples));
  if (data.mini_question) root.appendChild(renderMiniQuestion(data.mini_question));
}

async function load() {
  const { ok, status, data } = await api("GET", `/api/training/${encodeURIComponent(category)}`, undefined, opts);
  if (ok && data) {
    render(data);
    return;
  }
  if (status === 401) return;
  if (isRetryable(status)) {
    showError(root, errorText(status, data), load);
  } else {
    showError(root, errorText(status, data));
  }
}

if (root) load();
