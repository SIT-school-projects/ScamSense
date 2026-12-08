// Generate_Live_Page: one live pipeline pass shown as four panels (Requirements 15.1–15.14).
import { api, errorText, WAIT_TEXT } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { buildGenerateRequest, finalStatus, panelStates, NOT_RUN_TEXT } from "../lib/generate.js";
import { el, clear, announce, showError } from "../ui/dom.js";
import { questionCard } from "../ui/question.js";
import { displayName } from "../main.js";

const GENERATE_TIMEOUT_MS = 90000;
const PROGRESS_NOTICE = "Could not load the category list. Only Random is available.";

const form = document.getElementById("generate-form");
const categorySelect = document.getElementById("gen-category");
const categoryNotice = document.getElementById("category-notice");
const difficultySelect = document.getElementById("gen-difficulty");
const saveBox = document.getElementById("gen-save");
const submit = document.getElementById("gen-submit");
const progress = document.getElementById("gen-progress");
const root = document.getElementById("generate-root");

const onUnauthorized = () => location.assign(loginUrl(location.pathname));

const FINAL_STATUS_CLASS = Object.freeze({
  approved: "status--ok",
  flagged: "status--warn",
  rejected: "status--bad",
  error: "status--bad",
});

let running = false;

// ---------- Category list ----------

async function loadCategories() {
  const { ok, status, data } = await api("GET", "/api/progress", undefined, { onUnauthorized });
  if (status === 401) return;
  const categories = ok && data && Array.isArray(data.categories) ? data.categories : null;
  if (!categories) {
    categoryNotice.textContent = PROGRESS_NOTICE;
    categoryNotice.hidden = false;
    return;
  }
  for (const entry of categories) {
    if (!entry || typeof entry.category !== "string") continue;
    // The call simulator category has no generated questions (set by the server on <main>).
    if (entry.category === document.getElementById("main")?.dataset.callCategory) continue;
    categorySelect.appendChild(el("option", { value: entry.category }, displayName(entry.category)));
  }
}

// ---------- Progress indicator ----------

let tick = null;

function startProgress() {
  const started = Date.now();
  const update = () => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    progress.textContent = `Running pipeline… ${seconds} s`;
  };
  update();
  progress.hidden = false;
  tick = setInterval(update, 1000);
  // Announce once; the per-second counter is not a live region.
  announce("Running pipeline…");
}

function stopProgress() {
  if (tick !== null) clearInterval(tick);
  tick = null;
  progress.textContent = "";
  progress.hidden = true;
}

// ---------- Panels ----------

function yesNo(value) {
  return value ? "Yes" : "No";
}

function badge(text, cls) {
  return el("span", { class: ["status", cls] }, text);
}

function recipeContent(recipe) {
  return el("pre", {}, JSON.stringify(recipe ?? null, null, 2));
}

function questionContent(question) {
  if (!question || typeof question !== "object") return el("p", { class: "muted" }, "No question returned.");
  const flags = Array.isArray(question.red_flags) ? question.red_flags : [];
  return [
    questionCard(question, {
      name: "generated-question",
      selectable: false,
      highlightIndex: question.correct_index,
      legend: "Options",
    }),
    el("p", {}, el("strong", {}, "Kind: "), question.kind ?? "", " · ", el("strong", {}, "Difficulty: "), question.difficulty ?? ""),
    el("h3", {}, "Red flags"),
    flags.length > 0
      ? el("ul", {}, flags.map((flag) => el("li", {}, flag)))
      : el("p", { class: "muted" }, "None listed."),
    el("h3", {}, "Explanation"),
    el("p", {}, question.explanation ?? ""),
  ];
}

// validation: {passed, errors: [str]}. Each error is one failed rule.
function validationContent(validation) {
  if (!validation || typeof validation !== "object") return el("p", { class: "muted" }, "No result reported.");
  const errors = Array.isArray(validation.errors) ? validation.errors : [];
  const passed = validation.passed === true;
  return [
    el("p", {}, badge(passed ? "PASS" : "FAIL", passed ? "status--ok" : "status--bad"), passed ? " All code rules passed." : " Some code rules failed."),
    errors.length > 0
      ? el(
          "ul",
          { class: "rule-list" },
          errors.map((e) => el("li", {}, badge("FAIL", "status--bad"), " ", String(e))),
        )
      : null,
  ];
}

function chosenOptionText(checker, question) {
  const index = checker.best_index;
  if (typeof index !== "number") return "None";
  const options = question && Array.isArray(question.options) ? question.options : null;
  if (options && index >= 0 && index < options.length) return `Option ${index + 1}: ${options[index]}`;
  return `Option ${index + 1}`;
}

function checkerContent(checker, question) {
  if (!checker || typeof checker !== "object") return el("p", { class: "muted" }, "No verdict returned.");
  const row = (label, value) => el("p", {}, el("strong", {}, `${label}: `), value);
  return [
    row("Model", checker.model ?? ""),
    row("Chosen option", chosenOptionText(checker, question)),
    row("Ambiguous", yesNo(checker.ambiguous)),
    row("None correct", yesNo(checker.none_correct)),
    row("Reason", checker.reason ?? ""),
    row(
      "Agrees with answer key",
      badge(yesNo(checker.agrees), checker.agrees ? "status--ok" : "status--bad"),
    ),
  ];
}

function panel(title, state, buildContent) {
  const classes = ["panel"];
  const titleParts = [title];
  let body;
  if (state.state === "failed") {
    classes.push("panel--failed");
    titleParts.push(badge("Failed", "status--bad"));
    // Keep the stage's own output visible so the audience can see why it failed.
    body = [
      state.text ? el("p", {}, el("strong", {}, "Why: "), state.text) : null,
      buildContent(),
    ];
  } else if (state.state === "skipped") {
    classes.push("panel--skipped");
    body = el("p", {}, NOT_RUN_TEXT);
  } else {
    body = buildContent();
  }
  return el("section", { class: classes }, el("h2", { class: "panel__title" }, titleParts), body);
}

function renderTrace(trace) {
  const states = panelStates(trace);
  const status = finalStatus(trace);
  const savedId = trace.saved_question_id;
  const savedText = savedId !== null && savedId !== undefined ? `Yes (question #${savedId})` : "No";

  clear(root);
  root.appendChild(
    el(
      "div",
      { class: "stack" },
      el("p", {}, el("strong", {}, "Final status: "), badge(status, FINAL_STATUS_CLASS[status] || "status--bad")),
      el("p", {}, el("strong", {}, "Saved to pool: "), savedText),
      trace.generator_model ? el("p", {}, el("strong", {}, "Generator model: "), String(trace.generator_model)) : null,
      trace.mock ? el("p", { class: "notice" }, "This is a mock pipeline run. The real AI pipeline is not connected yet.") : null,
    ),
  );
  root.appendChild(
    el(
      "div",
      { class: "panels" },
      panel("1. Recipe", states.recipe, () => recipeContent(trace.recipe)),
      panel("2. Generated Question", states.question, () => questionContent(trace.question)),
      panel("3. Code Validation", states.validation, () => validationContent(trace.validation)),
      panel("4. Checker Verdict", states.checker, () => checkerContent(trace.checker, trace.question)),
    ),
  );
  announce(`Pipeline finished: ${status}. Saved to pool: ${savedText}.`);
}

// ---------- Generate ----------

function showMessage(text) {
  clear(root);
  root.appendChild(el("div", { class: "notice", role: "alert" }, el("p", {}, text)));
  announce(text);
}

async function generate() {
  if (running) return;
  running = true;
  submit.disabled = true;
  const body = buildGenerateRequest({
    category: categorySelect.value,
    difficulty: difficultySelect.value,
    save: saveBox.checked,
  });
  clear(root);
  startProgress();
  let response;
  try {
    response = await api("POST", "/api/admin/generate", body, {
      timeoutMs: GENERATE_TIMEOUT_MS,
      onUnauthorized,
    });
  } finally {
    stopProgress();
    running = false;
    submit.disabled = false;
  }
  const { ok, status, data } = response;
  if (ok && data && typeof data === "object") {
    renderTrace(data);
    return;
  }
  if (status === 401) return; // redirecting to login
  if (status === 429) {
    showMessage(WAIT_TEXT);
    return;
  }
  if (status >= 400 && status < 500) {
    showMessage(errorText(status, data));
    return;
  }
  showError(root, errorText(status, data), generate);
}

if (form) {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    generate();
  });
  loadCategories();
}
