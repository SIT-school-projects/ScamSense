// Test_Page: start an attempt, answer 5 questions, submit (Requirements 10.1–10.12).
// An attempt is only started when the learner presses "Start test", never on load.
import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { answeredCount, buildAnswers, canSubmit } from "../lib/test_state.js";
import { announce, clear, el, showError } from "../ui/dom.js";
import { questionCard } from "../ui/question.js";

const LOCKED_TEXT = "Complete training to unlock this test";
const UNAVAILABLE_TEXT = "This test is not available right now. Please try again later.";

const main = document.getElementById("main");
const category = main ? main.dataset.category || "" : "";
const startSection = document.getElementById("test-start");
const startButton = document.getElementById("start-test");
const startMessage = document.getElementById("start-message");
const questionsSection = document.getElementById("test-questions");

const onUnauthorized = () => location.assign(loginUrl(location.pathname));

function guard(event) {
  event.preventDefault();
  event.returnValue = "";
}

function showStartMessage(...children) {
  clear(startMessage);
  startMessage.appendChild(el("div", { class: "notice", role: "alert" }, ...children));
}

async function start() {
  startButton.disabled = true;
  clear(startMessage);
  const path = `/api/tests/${encodeURIComponent(category)}/start`;
  const { ok, status, data } = await api("POST", path, undefined, { onUnauthorized });

  if (ok && data && Array.isArray(data.questions) && data.questions.length > 0) {
    renderAttempt(data);
    return;
  }
  if (status === 401) return; // navigating to login

  if (status === 403) {
    showStartMessage(
      el("p", {}, LOCKED_TEXT),
      el("p", {}, el("a", { href: `/training/${encodeURIComponent(category)}` }, "Go to training")),
    );
    announce(LOCKED_TEXT);
    startButton.disabled = false;
    return;
  }
  if (status === 503) {
    showStartMessage(el("p", {}, UNAVAILABLE_TEXT));
    announce(UNAVAILABLE_TEXT);
    startButton.disabled = false;
    return;
  }
  // Network error, 5xx or other 4xx: show the message; the Start button is the retry.
  const text = ok ? errorText(500, null) : errorText(status, data);
  clear(startMessage);
  startMessage.appendChild(el("div", { class: "error-box", role: "alert" }, el("p", {}, text)));
  announce(text);
  startButton.disabled = false;
}

function renderAttempt({ attempt_id: attemptId, questions }) {
  const answers = new Map();
  const total = questions.length;
  let submitting = false;

  const counter = el("p", { class: "progress", "aria-live": "polite" });
  const submitButton = el("button", { type: "button", disabled: true }, "Submit answers");
  const message = el("div", { class: "form-message" });

  function refresh() {
    counter.textContent = `Answered ${answeredCount(questions, answers)} of ${total}`;
    submitButton.disabled = submitting || !canSubmit(questions, answers);
  }

  function setLocked(locked) {
    for (const input of questionsSection.querySelectorAll('input[type="radio"]')) {
      input.disabled = locked;
    }
  }

  async function submit() {
    if (submitting || !canSubmit(questions, answers)) return;
    submitting = true;
    setLocked(true);
    refresh();
    clear(message);

    const { ok, status, data } = await api(
      "POST",
      `/api/tests/${encodeURIComponent(attemptId)}/submit`,
      { answers: buildAnswers(questions, answers) },
      { onUnauthorized },
    );
    if (ok) {
      window.removeEventListener("beforeunload", guard);
      location.assign(`/result/${encodeURIComponent(attemptId)}`);
      return;
    }
    if (status === 401) return; // navigating to login

    // Keep the answers and the leave-page guard; let the learner try again.
    submitting = false;
    setLocked(false);
    refresh();
    const text = errorText(status, data);
    if (status === 0 || status >= 500) {
      showError(message, text, submit);
    } else {
      message.appendChild(el("div", { class: "error-box", role: "alert" }, el("p", {}, text)));
      announce(text);
    }
  }

  submitButton.addEventListener("click", submit);

  clear(questionsSection);
  questions.forEach((q, i) => {
    const card = questionCard(q, {
      name: `q-${q.id}`,
      selectable: true,
      legend: `Question ${i + 1} of ${total}`,
    });
    card.addEventListener("change", (event) => {
      const input = event.target;
      if (!(input instanceof HTMLInputElement) || input.type !== "radio") return;
      answers.set(q.id, Number(input.value));
      refresh();
    });
    questionsSection.appendChild(card);
  });
  questionsSection.appendChild(counter);
  questionsSection.appendChild(message);
  questionsSection.appendChild(el("div", { class: "actions" }, submitButton));

  refresh();
  window.addEventListener("beforeunload", guard);
  startSection.hidden = true;
  questionsSection.hidden = false;
  const firstInput = questionsSection.querySelector('input[type="radio"]');
  if (firstInput) firstInput.focus();
  announce(`Test started. ${total} questions.`);
}

if (startButton && startMessage && questionsSection && category) {
  startButton.addEventListener("click", start);
}
