// Test_Page (live tests, spec.md sections 3, 4 and 7, changed 8 Dec).
// "Start test" creates an attempt; the AI writes the 5 questions in the background.
// The page fetches one question at a time (polling while it is being written),
// the learner answers it, sees feedback, then moves to the next. After the 5th
// answer it links to the result page. An attempt only starts when the learner
// presses "Start test", never on load.
import { api, errorText } from "../lib/api.js";
import { loginUrl } from "../lib/nav.js";
import { announce, clear, el, showError } from "../ui/dom.js";
import { messageSkeleton } from "../ui/message.js";
import { questionCard } from "../ui/question.js";

const LOCKED_TEXT = "Complete training to unlock this test";
const UNAVAILABLE_TEXT = "This test is not available right now. Please try again later.";
const POLL_MS = 1500;
const GIVE_UP_MS = 150000; // the server falls back to checked pool questions well before this

const main = document.getElementById("main");
const category = main ? main.dataset.category || "" : "";
const startSection = document.getElementById("test-start");
const startButton = document.getElementById("start-test");
const startMessage = document.getElementById("start-message");
const questionsSection = document.getElementById("test-questions");

const onUnauthorized = () => location.assign(loginUrl(location.pathname));
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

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

  if (ok && data && data.attempt_id) {
    runAttempt(data.attempt_id, data.total || 5);
    return;
  }
  if (status === 401) return; // navigating to login

  if (status === 403) {
    showStartMessage(
      el("p", {}, LOCKED_TEXT),
      el("p", {}, el("a", { href: `/training/${encodeURIComponent(category)}` }, "Go to training")),
    );
    announce(LOCKED_TEXT);
  } else if (status === 503) {
    showStartMessage(el("p", {}, UNAVAILABLE_TEXT));
    announce(UNAVAILABLE_TEXT);
  } else {
    // Network error, 429, 5xx or other 4xx: show the message; the Start button is the retry.
    const text = ok ? errorText(500, null) : errorText(status, data);
    clear(startMessage);
    startMessage.appendChild(el("div", { class: "error-box", role: "alert" }, el("p", {}, text)));
    announce(text);
  }
  startButton.disabled = false;
}

function runAttempt(attemptId, total) {
  const base = `/api/tests/${encodeURIComponent(attemptId)}`;
  let score = 0;

  startSection.hidden = true;
  questionsSection.hidden = false;
  window.addEventListener("beforeunload", guard);

  // Progress dots: answered questions are filled, the current one is a ring.
  // The dots are decorative; the visually hidden line carries the meaning and
  // the score stays as visible text.
  function progressLine(n, answered = n) {
    const dots = el(
      "ol",
      { class: "progress-dots", "aria-hidden": "true" },
      Array.from({ length: total }, (_, i) =>
        el("li", { class: i < answered ? "is-done" : i === n ? "is-current" : null }),
      ),
    );
    return el(
      "div",
      { class: "progress" },
      dots,
      el("p", { class: "visually-hidden" }, `Question ${n + 1} of ${total}`),
      answered > 0 ? el("p", { class: "progress__score muted" }, `Score so far: ${score} of ${answered}`) : null,
    );
  }

  // Fetch question n, waiting while the AI writes and checks it.
  async function load(n) {
    clear(questionsSection);
    const waitText = el("p", { "aria-live": "polite" }, "Preparing your question…");
    questionsSection.appendChild(progressLine(n));
    questionsSection.appendChild(messageSkeleton(category));
    questionsSection.appendChild(
      el(
        "div",
        { class: "notice" },
        waitText,
        el("p", { class: "muted" }, "The AI is writing a new question just for you, and a second AI is checking the answer. This can take up to a minute."),
      ),
    );
    announce(`Preparing question ${n + 1}`);

    const began = Date.now();
    for (;;) {
      const { ok, status, data } = await api("GET", `${base}/questions/${n}`, undefined, { onUnauthorized });
      if (status === 200 && ok && data) {
        showQuestion(n, data);
        return;
      }
      if (status === 401) return;
      if (status === 202 || status === 0) {
        if (Date.now() - began > GIVE_UP_MS) break;
        const seconds = Math.round((Date.now() - began) / 1000);
        waitText.textContent = seconds >= 5 ? `Preparing your question… (${seconds} s)` : "Preparing your question…";
        await sleep(POLL_MS);
        continue;
      }
      // 404 (attempt replaced elsewhere), 409, 503 or 5xx
      const text = status === 404 ? "This test was replaced by a newer one. Please start again." : errorText(status, data);
      showError(questionsSection, text, status >= 500 && status !== 503 ? () => load(n) : null);
      if (status === 404 || status === 503) addRestart();
      return;
    }
    showError(questionsSection, "This is taking longer than expected.", () => load(n));
  }

  function addRestart() {
    window.removeEventListener("beforeunload", guard);
    questionsSection.appendChild(
      el("div", { class: "actions" }, el("a", { class: "button", href: location.pathname }, "Start again")),
    );
  }

  function showQuestion(n, q) {
    let choice = null;
    let sending = false;
    const check = el("button", { type: "button", disabled: true }, "Check answer");
    const message = el("div", { class: "form-message" });
    const card = questionCard(q, { name: `q-${q.id}`, selectable: true, legend: `Question ${n + 1} of ${total}`, category });

    card.addEventListener("change", (event) => {
      const input = event.target;
      if (!(input instanceof HTMLInputElement) || input.type !== "radio") return;
      choice = Number(input.value);
      check.disabled = sending;
    });

    async function send() {
      if (sending || choice === null) return;
      sending = true;
      check.disabled = true;
      for (const input of card.querySelectorAll('input[type="radio"]')) input.disabled = true;
      clear(message);
      const { ok, status, data } = await api("POST", `${base}/answer`, { n, choice }, { onUnauthorized });
      if (ok && data) {
        showFeedback(n, q, data);
        return;
      }
      if (status === 401) return;
      sending = false;
      for (const input of card.querySelectorAll('input[type="radio"]')) input.disabled = false;
      check.disabled = choice === null;
      const text = errorText(status, data);
      if (status === 0 || status >= 500) showError(message, text, send);
      else {
        message.appendChild(el("div", { class: "error-box", role: "alert" }, el("p", {}, text)));
        announce(text);
      }
    }
    check.addEventListener("click", send);

    clear(questionsSection);
    questionsSection.appendChild(progressLine(n));
    questionsSection.appendChild(card);
    questionsSection.appendChild(message);
    questionsSection.appendChild(el("div", { class: "actions" }, check));
    const first = card.querySelector('input[type="radio"]');
    if (first) first.focus();
    announce(`Question ${n + 1} of ${total}`);
  }

  function showFeedback(n, q, result) {
    if (result.correct) score += 1;
    const flags = Array.isArray(result.red_flags) ? result.red_flags : [];
    const last = Boolean(result.finished);
    const next = last
      ? el("a", { class: "button", href: `/result/${encodeURIComponent(attemptId)}` }, "See your result")
      : el("button", { type: "button" }, "Next question");
    if (last) {
      window.removeEventListener("beforeunload", guard);
    } else {
      next.addEventListener("click", () => load(n + 1));
    }
    const label = result.correct ? "Correct" : "Incorrect";

    clear(questionsSection);
    questionsSection.appendChild(progressLine(n, n + 1));
    questionsSection.appendChild(
      questionCard(q, {
        name: `review-${n}`,
        selectable: false,
        highlightIndex: result.correct_index,
        chosenIndex: result.chosen,
        legend: `Question ${n + 1}`,
        category,
      }),
    );
    questionsSection.appendChild(
      el(
        "section",
        { class: ["feedback", "stack", result.correct ? "qcard--correct" : "qcard--incorrect"] },
        // Icon and text both carry the result, so it is not shown by colour only.
        el(
          "h2",
          { class: ["feedback__banner", result.correct ? "feedback__banner--ok" : "feedback__banner--bad"], tabindex: "-1" },
          el("span", { class: "feedback__icon", "aria-hidden": "true" }, result.correct ? "✓" : "✗"),
          " ",
          el("span", { class: "visually-hidden" }, `Question ${n + 1}: `),
          label,
        ),
        el("p", {}, el("strong", {}, "Why: "), result.explanation ?? ""),
        flags.length > 0 ? [el("h3", {}, "Red flags"), el("ul", {}, flags.map((f) => el("li", {}, f)))] : null,
        last
          ? el("p", { class: "score" }, el("strong", {}, `Final score: ${result.score} / ${total}`), " ",
              el("span", { class: ["status", result.passed ? "status--ok" : "status--bad"] }, result.passed ? "PASSED" : "FAILED"))
          : null,
        el("div", { class: "actions" }, next),
      ),
    );
    const heading = questionsSection.querySelector(".feedback__banner");
    if (heading) heading.focus();
    announce(last ? `${label}. Final score ${result.score} out of ${total}.` : `${label}.`);
  }

  load(0);
}

if (startButton && startMessage && questionsSection && category) {
  startButton.addEventListener("click", start);
}
