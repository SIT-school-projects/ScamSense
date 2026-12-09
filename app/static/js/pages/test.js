// Test_Page (live tests, spec.md sections 3, 4 and 7, changed 8 Dec; app shell
// from the app-designs spec, Requirement 5).
// "Start test" creates an attempt; the AI writes the 5 questions in the background.
// The page fetches one question at a time (polling while it is being written),
// the learner answers it, sees feedback, then moves to the next. After the 5th
// answer it links to the result page. An attempt only starts when the learner
// presses "Start test", never on load.
// Everything is drawn inside an App_Shell for the category's app kind: a
// "ScamSense" conversation holds the start information, then each question
// arrives as its own conversation. #test-questions holds only the progress line.
import { api, errorText } from "../lib/api.js";
import { appKind, optionText } from "../lib/apps.js";
import { formatDate, t } from "../lib/i18n.js";
import { subjectOf } from "../lib/message.js";
import { loginUrl } from "../lib/nav.js";
import { createShell, replyCards } from "../ui/apps.js";
import { loaderSteps } from "../ui/loader.js";
import { announce, clear, el, showError } from "../ui/dom.js";

const POLL_MS = 1500;
const GIVE_UP_MS = 150000; // the server falls back to checked pool questions well before this
const RETRY_MS = 1000;
const START_ID = "start";

const main = document.getElementById("main");
const category = main ? main.dataset.category || "" : "";
const startSection = document.getElementById("test-start");
const startButton = document.getElementById("start-test");
const startMessage = document.getElementById("start-message");
const questionsSection = document.getElementById("test-questions");
const appMount = document.getElementById("test-app");

const onUnauthorized = () => location.assign(loginUrl(location.pathname));
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let shell = null;

function guard(event) {
  event.preventDefault();
  event.returnValue = "";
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

function showStartMessage(...children) {
  clear(startMessage);
  startMessage.appendChild(el("div", { class: "notice", role: "alert" }, ...children));
}

// One-line preview for the conversation list.
function previewOf(text) {
  const line = String(text ?? "").replace(/\s+/g, " ").trim();
  return line.length > 80 ? `${line.slice(0, 79)}…` : line;
}

// Mount the shell with a "ScamSense" conversation that holds the start section.
function mountShell() {
  shell = createShell({ kind: appKind(category), title: t("testpage.shell_title") });
  const thread = shell.addConversation({ id: START_ID, name: t("brand.name"), preview: t("testpage.before_start") });
  thread.messages.appendChild(startSection);
  appMount.appendChild(shell.root);
  shell.open(START_ID);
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
      el("p", {}, t("testpage.locked")),
      el("p", {}, el("a", { href: `/training/${encodeURIComponent(category)}` }, t("testpage.go_training"))),
    );
    announce(t("testpage.locked"));
  } else if (status === 503) {
    showStartMessage(el("p", {}, t("testpage.unavailable")));
    announce(t("testpage.unavailable"));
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
  shell.remove(START_ID);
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
      el("p", { class: "visually-hidden" }, t("testpage.question_of", { n: n + 1, total })),
      answered > 0 ? el("p", { class: "progress__score muted" }, t("testpage.score_so_far", { score, answered })) : null,
    );
  }

  function showProgress(n, answered = n) {
    clear(questionsSection);
    questionsSection.appendChild(progressLine(n, answered));
  }

  const convId = (n) => `q${n}`;

  // The conversation for question n: a placeholder until the question arrives.
  // A retry reuses (and empties) the existing one.
  function questionThread(n) {
    const id = convId(n);
    let thread;
    try {
      thread = shell.thread(id);
      thread.clear();
    } catch {
      thread = shell.addConversation({ id, name: t("testpage.question_name", { n: n + 1 }), preview: t("testpage.preparing") });
    }
    return thread;
  }

  // One loading state for the whole quiz: poll the status route until all 5
  // questions are ready, then continue with question 0.
  async function waitUntilReady() {
    showProgress(0);
    const thread = questionThread(0);
    shell.open(convId(0), { focus: true });
    clear(thread.status);
    thread.status.appendChild(
      el(
        "div",
        { class: "quiz-loader", role: "status" },
        el("div", { class: "quiz-loader__ring", "aria-hidden": "true" }),
        el("div", { class: "quiz-loader__icon", "aria-hidden": "true" }),
        el("p", { class: "quiz-loader__title" }, t("loading.quiz_title")),
        loaderSteps([t("loading.step_1"), t("loading.step_2"), t("loading.step_3")]),
      ),
    );
    announce(t("loading.quiz_announce"));

    const began = Date.now();
    for (;;) {
      const { ok, status, data } = await api("GET", `${base}/status`, undefined, { onUnauthorized });
      if (status === 401) return;
      if (ok && data && data.all_ready) {
        clear(thread.status);
        load(0);
        return;
      }
      if (status === 404 || status === 503) {
        clear(thread.status);
        const text = status === 404 ? t("testpage.replaced") : errorText(status, data);
        showError(thread.status, text, null);
        addRestart(thread);
        return;
      }
      if (!ok && status !== 0) {
        clear(thread.status);
        showError(thread.status, errorText(status, data), waitUntilReady);
        return;
      }
      if (Date.now() - began > GIVE_UP_MS) break;
      await sleep(POLL_MS);
    }
    clear(thread.status);
    showError(thread.status, t("testpage.slow"), waitUntilReady);
  }

  // Fetch question n, waiting while the AI writes and checks it.
  async function load(n) {
    showProgress(n);
    const thread = questionThread(n);
    shell.open(convId(n), { focus: true });
    clear(thread.status);

    const began = Date.now();
    for (;;) {
      const { ok, status, data } = await api("GET", `${base}/questions/${n}`, undefined, { onUnauthorized });
      if (status === 200 && ok && data) {
        showQuestion(n, data);
        return;
      }
      if (status === 401) return;
      if (status === 202 || status === 0) {
        // Normally every question is ready already; quietly try again.
        if (Date.now() - began > GIVE_UP_MS) break;
        await sleep(RETRY_MS);
        continue;
      }

      // 404 (attempt replaced elsewhere), 409, 503 or 5xx
      const text = status === 404 ? t("testpage.replaced") : errorText(status, data);
      showError(thread.status, text, status >= 500 && status !== 503 ? () => load(n) : null);
      if (status === 404 || status === 503) addRestart(thread);
      return;
    }
    showError(thread.status, t("testpage.slow"), () => load(n));
  }

  function addRestart(thread) {
    window.removeEventListener("beforeunload", guard);
    thread.status.appendChild(
      el("div", { class: "actions" }, el("a", { class: "button", href: location.pathname }, t("testpage.start_again"))),
    );
  }

  function showQuestion(n, q) {
    const id = convId(n);
    const thread = shell.thread(id);
    const options = Array.isArray(q.options) ? q.options : [];
    const name = String(q.brand_name ?? "").trim() || t("msg.unknown_sender");
    const domain = q.official_domain ? String(q.official_domain) : "";
    const { subject, body } = subjectOf(q.message_text);

    clear(thread.status);
    shell.setState(id, {
      name,
      subject: subject || "",
      description: domain ? t("question.official_domain", { domain }) : "",
      preview: previewOf(body),
    });
    thread.incoming(q, { from: name, address: domain ? `noreply@${domain}` : null });

    let choice = null;
    let sending = false;
    const check = el("button", { type: "button", disabled: true }, t("testpage.check_answer"));
    const message = el("div", { class: "form-message" });
    const cards = replyCards({ name: `q-${q.id}`, legend: t("option.choose_reply"), options });
    const radios = () => cards.querySelectorAll('input[type="radio"]');

    cards.addEventListener("change", (event) => {
      const input = event.target;
      if (!(input instanceof HTMLInputElement) || input.type !== "radio") return;
      choice = Number(input.value);
      check.disabled = sending;
    });

    async function send() {
      if (sending || choice === null) return;
      sending = true;
      check.disabled = true;
      for (const input of radios()) input.disabled = true;
      clear(message);
      const { ok, status, data } = await api("POST", `${base}/answer`, { n, choice }, { onUnauthorized });
      if (ok && data) {
        showFeedback(n, q, data);
        return;
      }
      if (status === 401) return;
      sending = false;
      for (const input of radios()) input.disabled = false;
      check.disabled = choice === null;
      const text = errorText(status, data);
      if (status === 0 || status >= 500) showError(message, text, send);
      else {
        message.appendChild(el("div", { class: "error-box", role: "alert" }, el("p", {}, text)));
        announce(text);
      }
    }
    check.addEventListener("click", send);

    thread.compose(el("div", { class: "stack" }, cards, message, el("div", { class: "actions" }, check)));
    shell.open(id);
    const first = cards.querySelector('input[type="radio"]');
    if (first) first.focus();
    announce(t("testpage.question_of", { n: n + 1, total }));
  }

  function showFeedback(n, q, result) {
    if (result.correct) score += 1;
    const id = convId(n);
    const thread = shell.thread(id);
    const options = Array.isArray(q.options) ? q.options : [];
    const flags = Array.isArray(result.red_flags) ? result.red_flags : [];
    const last = Boolean(result.finished);
    const label = result.correct ? t("testpage.correct") : t("testpage.incorrect");
    const chosenText = optionText(options[result.chosen] ?? "");
    const correctText = optionText(options[result.correct_index] ?? "");

    const next = last
      ? el("a", { class: "button", href: `/result/${encodeURIComponent(attemptId)}` }, t("testpage.see_result"))
      : el("button", { type: "button" }, t("testpage.next_question"));
    const nextRow = el("div", { class: "actions" }, next);
    if (last) {
      window.removeEventListener("beforeunload", guard);
    } else {
      // One use only: the button leaves this (now read-only) conversation.
      next.addEventListener("click", () => {
        nextRow.remove();
        load(n + 1);
      });
    }

    // Only the current conversation accepts an answer.
    thread.compose(null);
    showProgress(n, n + 1);
    thread.outgoing(chosenText);
    const feedback = el(
      "section",
      { class: ["feedback", "stack", result.correct ? "qcard--correct" : "qcard--incorrect"] },
      // Icon and text both carry the result, so it is not shown by colour only.
      el(
        "h3",
        { class: ["feedback__banner", result.correct ? "feedback__banner--ok" : "feedback__banner--bad"], tabindex: "-1" },
        el("span", { class: "feedback__icon", "aria-hidden": "true" }, result.correct ? "✓" : "✗"),
        " ",
        el("span", { class: "visually-hidden" }, t("testpage.question_colon", { n: n + 1 })),
        label,
      ),
      correctText ? el("p", {}, el("strong", {}, t("testpage.correct_answer")), " ", correctText) : null,
      flags.length > 0 ? [el("h4", {}, t("testpage.red_flags")), el("ul", {}, flags.map((f) => el("li", {}, f)))] : null,
      el("p", {}, el("strong", {}, t("testpage.why")), " ", result.explanation ?? ""),
      sourceNote(result.source),
      last
        ? el("p", { class: "score" }, el("strong", {}, t("testpage.final_score", { score: result.score, total })), " ",
            el("span", { class: ["status", result.passed ? "status--ok" : "status--bad"] }, result.passed ? t("testpage.passed") : t("testpage.failed")))
        : null,
      nextRow,
    );
    // The feedback arrives as an Incoming reply from "Quiz". Mail shows the
    // sender in its From line; bubbles get a visible "Quiz" label instead.
    if (shell.kind === "plain") {
      thread.note(feedback);
    } else if (shell.kind === "mail") {
      const { subject } = subjectOf(q.message_text);
      thread.incoming(feedback, { from: t("testpage.quiz_sender"), subject: subject ? t("testpage.reply_subject", { subject }) : t("testpage.your_answer") });
    } else {
      feedback.prepend(el("p", { class: "muted" }, el("strong", {}, t("testpage.quiz_sender"))));
      thread.incoming(feedback, { from: t("testpage.quiz_sender") });
    }
    shell.setState(id, { answered: result.correct ? "correct" : "incorrect", preview: label });
    const heading = feedback.querySelector(".feedback__banner");
    if (heading) heading.focus();
    announce(last ? t("testpage.announce_final", { label, score: result.score, total }) : t("testpage.announce_label", { label }));
  }

  waitUntilReady();
}

if (startSection && startButton && startMessage && questionsSection && appMount && category) {
  mountShell();
  startButton.addEventListener("click", start);
}
